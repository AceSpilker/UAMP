"""访问日志采集（Celery 任务 audit.ship_access_log，每 30 秒）：增量读取 Nginx 的访问日志、解析、关联应用、分批入库。

链路：Nginx 在每个应用 location 里写一行 JSON → 共享卷上的 uamp-access.json → 这里读取 → access_log 表。

几条不能变的约定
- 位点是权威数据，只在数据库里（audit_checkpoint 表）。每一批日志与新的位点在同一个事务里写入：
  提交成功位点才前移；失败则整批回滚、位点不动，下一轮从上一次提交的位置重读——不重复入库，也不会丢。
- 位点行在事务里被锁住，并发的采集任务因此排队，不会读到同一段日志。
- 文件身份是"设备号:inode"。logrotate 先改名、再让 Nginx 重开文件：身份一变，先把改名后的旧文件
  （<名字>.1，inode 不变）从位点读到末尾，再从 0 读新文件；旧文件已经找不到了就从新文件开头读并告警。
- 末尾还没有换行符的半行留给下一轮；每批最多 1000 行。
"""
from __future__ import annotations

import json
import logging
import os
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from django.conf import settings
from django.db import transaction
from django.db.models import QuerySet
from django.utils import timezone

from common.exceptions.errors import param_error
from common.utils.time import format_dt, parse_iso8601

from ..filters import AccessLogFilterSet
from ..models import RESULT_ALLOW, RESULT_ERROR, RESULT_FORBIDDEN, RESULT_UNAUTHORIZED, AccessLog, Checkpoint
from .checkpoints import advance_checkpoint, lock_checkpoint

logger = logging.getLogger("uamp.audit")

BATCH_MAX_LINES = 1000                 # 每批最多 1000 行
READ_CHUNK = 256 * 1024
MAX_LINE_BYTES = 1024 * 1024           # 一行 JSON 日志通常不到 2KB；超过 1MB 且没有换行的内容不是日志行
ROTATED_SUFFIXES = (".1", ".2", ".3")  # logrotate 保留 3 天，最近一份不压缩
TIME_BUDGET = 20.0                     # 一轮最多读 20 秒：任务每 30 秒一次，不能让两轮叠在一起
BAD_LINE_PREVIEW = 120                 # 记录无法解析的行时只留前 120 个字符

PATH_MAX, USER_AGENT_MAX, IP_MAX, CODE_MAX, METHOD_MAX = 2048, 512, 64, 64, 10

MAX_RANGE = timedelta(days=90)         # 访问日志查询的时间范围上限
CHUNK_ROWS = 2000                      # 导出时每次从数据库取 2000 行

ACCESS_LOG_FIELDS = (
    "id", "request_time", "session_id", "code_id", "application_id", "app_code", "method", "path",
    "status_code", "request_ms", "ip", "user_agent", "result",
)


# ------------------------------------------------------------------ 读取
@dataclass(frozen=True)
class Source:
    """这一批从哪个文件、哪个偏移开始读。"""

    path: str
    ident: str
    offset: int
    switched: bool          # 正在读改名后的旧文件，读完才会切换到新文件
    rotated: bool           # 本次定位时才发现文件已经轮转


@dataclass(frozen=True)
class _ReadResult:
    lines: list[bytes]
    offset: int             # 最后一条完整行之后的偏移，即新的位点
    more: bool              # 文件里还有没读的内容（不含末尾不完整的半行）


def _ident(stat: os.stat_result) -> str:
    return f"{stat.st_dev}:{stat.st_ino}"


def _stat(path: str) -> os.stat_result | None:
    try:
        return os.stat(path)
    except OSError:
        return None


def _find_rotated(path: str, ident: str) -> tuple[str, os.stat_result] | None:
    """位点记录的文件被 logrotate 改名后，在 <名字>.1 … .3 里按 inode 找它。"""
    for suffix in ROTATED_SUFFIXES:
        candidate = path + suffix
        stat = _stat(candidate)
        if stat is not None and _ident(stat) == ident:
            return candidate, stat
    return None


def _locate(path: str, checkpoint: Checkpoint) -> Source | None:
    """决定这一批从哪里读。返回 None 表示暂时没有可读的文件（日志还没产生，或轮转的新文件还没创建）。"""
    live = _stat(path)
    live_ident = _ident(live) if live is not None else None
    if not checkpoint.file_ident:                              # 第一次运行：从当前文件开头读
        return Source(path, live_ident, 0, switched=False, rotated=False) if live is not None else None
    if live is not None and live_ident == checkpoint.file_ident:
        if live.st_size < checkpoint.file_offset:               # 文件在原位置被截断（重建）
            logger.warning("访问日志文件被截断（%s），从开头重新读取", path)
            return Source(path, live_ident, 0, switched=False, rotated=True)
        return Source(path, live_ident, checkpoint.file_offset, switched=False, rotated=False)

    # 位点记录的文件已经不是当前文件：logrotate 把它改名了
    rotated = _find_rotated(path, checkpoint.file_ident)
    if rotated is not None and rotated[1].st_size > checkpoint.file_offset:
        logger.info("访问日志已轮转：先把改名后的旧文件 %s 从位点读到末尾", rotated[0])
        return Source(rotated[0], checkpoint.file_ident, checkpoint.file_offset, switched=True, rotated=True)
    if rotated is None:
        logger.warning(
            "采集位点指向的日志文件（%s）已被轮转掉：从新文件开头读取，位点之后的旧日志无法补回",
            checkpoint.file_ident,
        )
    if live is None:                                           # 新文件还没创建：下一轮再切换
        return None
    return Source(path, live_ident, 0, switched=False, rotated=True)


def _read_lines(fd: int, offset: int, limit: int) -> _ReadResult:
    """从 offset 读最多 limit 条完整行。末尾没有换行符的半行不算，留给下一轮；新的位点停在最后一条完整行之后。"""
    os.lseek(fd, offset, os.SEEK_SET)
    lines: list[bytes] = []
    new_offset = offset
    pending = b""                       # 已读出、但还不构成完整行的字节
    eof = False
    while len(lines) < limit:
        chunk = os.read(fd, READ_CHUNK)
        if not chunk:
            eof = True
            break
        data = pending + chunk
        cut = data.rfind(b"\n")
        if cut < 0:
            if len(data) > MAX_LINE_BYTES:          # 不是日志行（超长且没有换行）：跳过，免得采集卡在这里
                logger.warning("访问日志里出现没有换行的超长内容（%d 字节，偏移 %d），已跳过", len(data), new_offset)
                new_offset += len(data)
                pending = b""
            else:
                pending = data
            continue
        pending = data[cut + 1:]                     # 最后一个换行符之后是不完整的半行
        rows = data[:cut].split(b"\n")
        room = limit - len(lines)
        taken, left = rows[:room], rows[room:]
        lines.extend(taken)
        new_offset += sum(len(line) + 1 for line in taken)
        if left:                                     # 这一批的条数满了，剩下的留给下一批
            break
    return _ReadResult(lines=lines, offset=new_offset, more=not eof)


# ------------------------------------------------------------------ 解析
def derive_result(status_code: int) -> str:
    """访问结果，规则固定：

    401 → unauthorized；403 → forbidden；5xx → error；其余 → allow。

    设计里写的是"403 且无会话标识为 forbidden"：鉴权被拦下的 403 一定没有会话标识；带会话标识的 403
    是应用自己拒绝的，同样是无权限。所以 403 一律记 forbidden，不必再看会话标识。
    """
    if status_code == 401:
        return RESULT_UNAUTHORIZED
    if status_code == 403:
        return RESULT_FORBIDDEN
    if status_code >= 500:
        return RESULT_ERROR
    return RESULT_ALLOW


def _to_int(value: Any) -> int | None:
    if isinstance(value, bool) or value is None:
        return None
    text = str(value).strip()
    if text.isdigit():
        return int(text)
    return None


def _to_float(value: Any) -> float | None:
    if isinstance(value, bool) or value is None:
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if number == number else None      # 排除 NaN


def _clip(value: Any, limit: int) -> str:
    return str(value or "").strip()[:limit]


def _optional(value: Any, limit: int) -> str | None:
    return _clip(value, limit) or None


def parse_line(raw: bytes | str) -> AccessLog | None:
    """解析一行 Nginx 的 JSON 日志，返回还没有入库的 AccessLog；不是合法的日志行时返回 None。

    字段映射（Nginx → access_log）：time → request_time（按日志自带的时区偏移换成北京时间）、
    sid → session_id、code → code_id、app → app_code、method、uri → path、status → status_code、
    rt → request_ms（秒 → 毫秒）、ip、ua → user_agent。urt、bytes、upstream 只留在文件里，不入库。
    """
    if isinstance(raw, bytes):
        if len(raw) > MAX_LINE_BYTES:
            return None
        raw = raw.decode("utf-8", errors="replace")
    try:
        data = json.loads(raw.strip())
    except ValueError:
        return None
    if not isinstance(data, dict):
        return None
    request_time = parse_iso8601(_clip(data.get("time"), 64))
    status_code = _to_int(data.get("status"))
    seconds = _to_float(data.get("rt"))
    uri = data.get("uri")
    if request_time is None or status_code is None or seconds is None or not isinstance(uri, str):
        return None
    return AccessLog(
        request_time=request_time,
        session_id=_to_int(data.get("sid")),
        code_id=_to_int(data.get("code")),
        application_id=None,                         # 由采集任务按路径重新匹配
        app_code=_optional(data.get("app"), CODE_MAX),
        method=_clip(data.get("method"), METHOD_MAX).upper(),
        path=uri[:PATH_MAX],
        status_code=status_code,
        request_ms=max(0, round(seconds * 1000)),
        ip=_clip(data.get("ip"), IP_MAX),
        user_agent=_optional(data.get("ua"), USER_AGENT_MAX),
        result=derive_result(status_code),
        created_by=0,                                # 日志由 Nginx 产生，不是管理员操作
        updated_by=0,
    )


def _match_rule(path: str) -> Any:
    """按请求路径匹配代理规则：代理模块的服务（别的组实现），延迟导入。"""
    from apps.proxy.services import match_rule

    return match_rule(path)


def _load_app_codes(ids: set[int]) -> dict[int, str]:
    """应用编码：优先用代理模块的 app_codes，没有就经应用模块的 apps_by_ids 取。"""
    try:
        from apps.proxy.services import app_codes
    except (ImportError, AttributeError):
        from apps.application.services import apps_by_ids

        return {app_id: app.code for app_id, app in apps_by_ids(ids).items()}
    return app_codes(ids)


class RuleMatcher:
    """一轮采集内"请求路径 → 应用"的映射。一轮结束即丢弃，下一轮重新从数据库取，保证应用信息始终准确。"""

    def __init__(
        self,
        match: Callable[[str], Any] | None = None,
        app_codes: Callable[[set[int]], dict[int, str]] | None = None,
    ) -> None:
        self._match = match
        self._app_codes = app_codes
        self._apps: dict[str, int | None] = {}       # 按路径首段缓存匹配结果
        self._codes: dict[int, str] = {}

    def resolve(self, uri: str) -> int | None:
        """请求路径对应的应用 id；没有规则（或规则没有关联应用）时返回 None。"""
        segment = "/" + uri.lstrip("/").split("/", 1)[0].split("?", 1)[0]
        if segment not in self._apps:
            self._apps[segment] = self._lookup(uri.split("?", 1)[0])
        return self._apps[segment]

    def _lookup(self, path: str) -> int | None:
        try:
            rule = (self._match or _match_rule)(path)
        except Exception:
            logger.exception("访问日志按路径匹配规则失败：这一轮先按未匹配处理")
            return None
        application_id = getattr(rule, "application_id", None)
        return int(application_id) if application_id is not None else None

    def codes_for(self, application_ids: set[int]) -> dict[int, str]:
        """一批里出现过的应用的编码，一次取回并缓存；取不到的沿用日志里的 app 字段。"""
        missing = {app_id for app_id in application_ids if app_id not in self._codes}
        if missing:
            try:
                found = {
                    int(key): str(value)
                    for key, value in ((self._app_codes or _load_app_codes)(missing) or {}).items()
                }
            except Exception:
                logger.exception("读取应用编码失败：这一轮沿用日志里的应用编码")
                found = {}
            for app_id in missing:
                self._codes[app_id] = found.get(app_id, "")
        return {app_id: self._codes[app_id] for app_id in application_ids if self._codes.get(app_id)}


# ------------------------------------------------------------------ 入库
def ship_batch(*, log_path: str | None = None, matcher: RuleMatcher | None = None) -> tuple[int, bool, int, bool]:
    """入库一批（最多 1000 行）。返回 (入库行数, 是否紧接着还有内容要读, 跳过的行数, 是否发生了轮转)。

    读文件、写日志、前移位点都在同一个事务里，位点行在这期间被锁住。
    """
    path = log_path or settings.NGINX_ACCESS_LOG_PATH
    matcher = matcher or RuleMatcher()
    with transaction.atomic():
        checkpoint = lock_checkpoint()
        source = _locate(path, checkpoint)
        if source is None:
            return 0, False, 0, False
        try:
            handle = os.open(source.path, os.O_RDONLY)
        except OSError:
            return 0, False, 0, False               # 定位之后文件又被轮转：下一轮按新的位点重新定位
        try:
            if _ident(os.fstat(handle)) != source.ident:
                return 0, False, 0, False           # 同名文件已经换成新文件（inode 变了）
            read = _read_lines(handle, source.offset, BATCH_MAX_LINES)
        finally:
            os.close(handle)

        rows: list[AccessLog] = []
        wanted: set[int] = set()
        bad: list[str] = []
        skipped = 0
        offset = source.offset
        for raw in read.lines:
            row = parse_line(raw)
            if row is None:
                skipped += 1
                if len(bad) < 3:                     # 只留前几行的预览，够定位问题即可
                    bad.append(f"@{offset} {raw[:BAD_LINE_PREVIEW].decode('utf-8', errors='replace')!r}")
            else:
                application_id = matcher.resolve(row.path)
                if application_id is not None:
                    row.application_id = application_id
                    wanted.add(application_id)
                rows.append(row)
            offset += len(raw) + 1
        if skipped:
            logger.warning("访问日志有 %d 行无法解析，已跳过（文件 %s）：%s", skipped, source.path, "；".join(bad))
        codes = matcher.codes_for(wanted)
        for row in rows:
            if row.application_id in codes:
                row.app_code = codes[row.application_id]
        if rows:
            AccessLog.objects.bulk_create(rows, batch_size=BATCH_MAX_LINES)
        advance_checkpoint(checkpoint, source.ident, read.offset)
    more = read.more or (source.switched and _stat(path) is not None)     # 旧文件读完了就接着读新文件
    return len(rows), more, skipped, source.rotated


def ship_once(
    *, log_path: str | None = None, matcher: RuleMatcher | None = None, time_budget: float = TIME_BUDGET
) -> dict[str, int | bool]:
    """采集任务的主体：一批一批读到没有新内容，或用完时间预算为止（落后很多时留到下一轮继续）。"""
    started = time.monotonic()
    matcher = matcher or RuleMatcher()
    summary: dict[str, int | bool] = {"shipped": 0, "skipped": 0, "batches": 0, "rotated": False}
    more = True
    while more and time.monotonic() - started < time_budget:
        rows, more, skipped, rotated = ship_batch(log_path=log_path, matcher=matcher)
        summary["shipped"] = int(summary["shipped"]) + rows
        summary["skipped"] = int(summary["skipped"]) + skipped
        summary["batches"] = int(summary["batches"]) + 1
        summary["rotated"] = bool(summary["rotated"]) or rotated
    if summary["shipped"] or summary["skipped"] or summary["rotated"]:
        logger.info(
            "访问日志采集：入库 %d 行，跳过 %d 行，%d 批%s",
            summary["shipped"], summary["skipped"], summary["batches"],
            "（文件已轮转）" if summary["rotated"] else "",
        )
    return summary


# ------------------------------------------------------------------ 查询（访问日志页，接口在 apps.monitor.views）
def resolve_time_range(query: dict[str, Any], *, now: datetime | None = None) -> tuple[datetime, datetime]:
    """把 start_time + end_time 或 recent_hours 换成 [开始, 结束]。两者都没有时抛字段级参数错误（10001）。

    数据库是共享实例、缓冲池不大，不带时间范围的查询会被拒绝：按月分区裁剪之后只扫涉及的月份。
    """
    now = now or timezone.now()
    start, end = query.get("start_time"), query.get("end_time")
    if start is not None and end is not None:
        return start, end
    hours = query.get("recent_hours")
    if hours:
        end = now.replace(second=0, microsecond=0)       # 取整到分钟：翻页时时间范围保持不变
        return end - timedelta(hours=int(hours)), end
    raise param_error(
        "time_range", "请提供时间范围：start_time 与 end_time（跨度不超过 90 天），或 recent_hours（1–720）"
    ) from None


def _ordering(ordering: str | None) -> tuple[str, ...]:
    """默认按请求时间倒序。采集按文件顺序入库，id 随请求时间递增：按 id 排序与按 request_time 排序的结果相同，
    却能直接走主键，不必给时间范围内的几十万行排序。"""
    return ("id",) if ordering == "request_time" else ("-id",)


def filter_access_logs(query: dict[str, Any], *, now: datetime | None = None) -> QuerySet[AccessLog]:
    """访问日志查询。query 是 AccessLogQuerySerializer 校验后的数据；时间范围必填。结果始终分页。"""
    start, end = resolve_time_range(query, now=now)
    queryset = AccessLog.objects.filter(request_time__gte=start, request_time__lte=end)
    queryset = AccessLogFilterSet(data=query, queryset=queryset).qs
    return queryset.order_by(*_ordering(query.get("ordering")))


def access_log_rows(queryset: QuerySet[AccessLog]) -> Iterator[tuple]:
    """导出用的行：字段顺序与列表一致（ACCESS_LOG_FIELDS），边取边产出，不把十万行放进内存。"""
    for row in queryset.values_list(*ACCESS_LOG_FIELDS).iterator(chunk_size=CHUNK_ROWS):
        yield (row[0], format_dt(row[1]), *row[2:])


__all__ = [
    "ACCESS_LOG_FIELDS",
    "BATCH_MAX_LINES",
    "RuleMatcher",
    "access_log_rows",
    "derive_result",
    "filter_access_logs",
    "parse_line",
    "resolve_time_range",
    "ship_batch",
    "ship_once",
]
