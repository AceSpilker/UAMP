"""数据清理（Celery 任务 system.cleanup_data，每日 03:00）：按保留期给过期数据打删除标记。

平台里只有逻辑删除：清理只做分批 UPDATE，不产生任何 DELETE / TRUNCATE / DROP（运行账号在数据库
层面也没有这些权限）。updated_at 取任务传入的北京时间，语句里不用 NOW()——它的结果取决于会话时区。

为什么用原始 SQL
    要清理的表分属 authorization、permission、monitor、nginx_manager 四个模块。依赖规则不允许 system
    反向导入它们的模型，这些模块也没有约定清理用的服务函数，所以统一经 connection.cursor() 执行原始
    SQL：表名、列名取自数据库设计文档，全部是本文件里的常量，不接收外部输入。

两种分批方式（每批最多 5000 行；有改动的批与批之间停 0.2 秒）
    mark_in_range     小表：一次圈出全部待标记行的主键区间，再按主键范围逐批打标记。
    mark_with_cursor  大表：访问日志按月分区、健康检查记录每天十万级，而且已标记的行越积越多，每轮
                      从头扫一遍的代价随数据量线性增长。游标记住"上次走到哪个 id"，下一轮从那里继续。
                      游标只是可重建的进度提示，放在 Redis；丢了（被淘汰、Redis 重启）或每月 1 日，
                      就从头全量走一遍，结果相同，只是慢一次。
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from django.db import connection
from django.utils import timezone

from common import cache
from common.exceptions.errors import BizError
from common.utils.time import format_dt, parse_dt

from .config import get_config

logger = logging.getLogger("uamp.system")

BATCH_SIZE = 5000                 # 每批最多 5000 行：单批几十毫秒，不产生大事务
BATCH_PAUSE = 0.2                 # 批与批之间停 0.2 秒，不阻塞采集任务写入
EPOCH = datetime(2000, 1, 1)      # 不分区的小表没有时间下界，取一个足够早的常量
CONFIG_HISTORY_KEEP = 200         # 配置历史只保留最近 200 个版本可查
CURSOR_KEY = "uamp:cleanup:cursor:{name}"
CURSOR_TTL = 60 * 60 * 24 * 180   # 游标每天刷新，很久没跑才过期
CURSOR_BACKUP_IDS = 1000          # 游标回退的 id 数：容许极小范围内后写入的记录时间更早
CURSOR_TIME_MARGIN = timedelta(minutes=10)

Sleep = Callable[[float], None]


@dataclass(frozen=True)
class MarkSpec:
    """一张表的过期规则。标识符全部来自本文件的常量，不接收外部输入。

    column：判断是否过期的列（或表达式），过期条件是 lower <= column < cutoff；
    where ：附加条件，只写带字面量的 SQL 片段，例如 status = 'healthy'。
    """

    name: str
    table: str
    column: str
    where: str = ""

    @property
    def extra(self) -> str:
        return f" AND {self.where}" if self.where else ""


USAGE_SPEC = MarkSpec("auth_code_usage", "auth_code_usage", "created_at")
# 已结束的会话按结束时间算保留期；没有结束时间的（例如一直停在 active）按过期时间算
SESSION_SPEC = MarkSpec(
    "auth_session", "auth_session", "COALESCE(ended_at, expires_at)", "status IN ('ended', 'revoked', 'expired')",
)
OPERATION_LOG_SPEC = MarkSpec("operation_log", "operation_log", "created_at")
HEALTHY_SPEC = MarkSpec("app_health_check_healthy", "app_health_check", "checked_at", "status = 'healthy'")
UNHEALTHY_SPEC = MarkSpec("app_health_check_unhealthy", "app_health_check", "checked_at", "status = 'unhealthy'")
# 当前生效版本永远不打标记；"过期"指版本号小于第 200 新的版本
HISTORY_SPEC = MarkSpec("nginx_config_history", "nginx_config_history", "version_no", "is_current = 0")


# ------------------------------------------------------------------ 语句（只 UPDATE，不出现 DELETE / TRUNCATE / DROP）
def _select_range_sql(spec: MarkSpec) -> str:
    return (
        f"SELECT MIN(id), MAX(id) FROM {spec.table} "
        f"WHERE is_deleted = 0 AND {spec.column} >= %s AND {spec.column} < %s{spec.extra}"
    )


def _probe_sql(spec: MarkSpec) -> str:
    return (
        f"SELECT id FROM {spec.table} WHERE id >= %s AND is_deleted = 0 "
        f"AND {spec.column} >= %s AND {spec.column} < %s{spec.extra} ORDER BY id LIMIT 1"
    )


def _next_sql(spec: MarkSpec) -> str:
    return f"SELECT id FROM {spec.table} WHERE id >= %s AND {spec.column} >= %s{spec.extra} ORDER BY id LIMIT 1"


def _mark_sql(spec: MarkSpec) -> str:
    return (
        f"UPDATE {spec.table} SET is_deleted = 1, updated_by = 0, updated_at = %s "
        f"WHERE is_deleted = 0 AND {spec.column} >= %s AND {spec.column} < %s{spec.extra} AND id BETWEEN %s AND %s"
    )


# ------------------------------------------------------------------ 分批打标记
def _mark_range(cur: Any, spec: MarkSpec, lower: Any, cutoff: Any, now: datetime, sleep: Sleep) -> int:
    """[lower, cutoff) 区间内待标记的行：按主键范围每批 5000 行，直到区间末尾。返回标记的行数。"""
    cur.execute(_select_range_sql(spec), (lower, cutoff))
    row = cur.fetchone()
    if not row or row[0] is None:
        return 0
    first, last = int(row[0]), int(row[1])
    marked = 0
    start = first
    while start <= last:
        end = min(start + BATCH_SIZE - 1, last)
        cur.execute(_mark_sql(spec), (now, lower, cutoff, start, end))
        affected = int(cur.rowcount or 0)
        if affected:
            marked += affected
            if end < last:
                sleep(BATCH_PAUSE)                 # 最后一批之后不用再停
        start = end + 1
    return marked


def mark_in_range(
    conn: Any, spec: MarkSpec, *, lower: Any, cutoff: Any, now: datetime, sleep: Sleep = time.sleep
) -> int:
    """小表的打标记方式：一次圈出主键区间再逐批执行。返回标记的行数。"""
    with conn.cursor() as cur:
        return _mark_range(cur, spec, lower, cutoff, now, sleep)


def _walk(
    cur: Any, spec: MarkSpec, cursor: int, lower: datetime, cutoff: datetime, now: datetime, sleep: Sleep
) -> tuple[int, int]:
    """从 cursor 起向后找未标记的过期行，每找到一条就以它为起点打一批（主键范围 5000）。

    相邻两批之间的空档由查询直接跳过，所以自动递增留下的空洞不多花一条语句。返回 (新的游标, 标记的行数)。
    """
    marked = 0
    while True:
        cur.execute(_probe_sql(spec), (cursor, lower, cutoff))
        row = cur.fetchone()
        if row is None or row[0] is None:
            break
        start = int(row[0])
        end = start + BATCH_SIZE - 1
        cur.execute(_mark_sql(spec), (now, lower, cutoff, start, end))
        affected = int(cur.rowcount or 0)
        if affected:
            marked += affected
            sleep(BATCH_PAUSE)
        cursor = end + 1
    return cursor, marked


def mark_with_cursor(
    conn: Any,
    spec: MarkSpec,
    *,
    cutoff: datetime,
    now: datetime,
    lower: datetime = EPOCH,
    windows: Callable[[datetime, datetime], Iterable[tuple[datetime, datetime]]] | None = None,
    full: bool = False,
    sleep: Sleep = time.sleep,
) -> int:
    """大表的打标记方式：从上一轮的游标继续，只处理 [上次截止时间, cutoff) 里新过期的行。

    - windows：把时间区间再切开（访问日志按自然月切，语句里的日期字面量落在同一个月内才能做分区裁剪）；
    - lower：没有游标（首次运行、游标丢失）或 full=True 时从头全量走，时间下界取它；
    - 行的 id 随时间递增（采集按文件顺序入库），所以游标只需要向前走。返回标记的行数。
    """
    previous = None if full else _load_cursor(spec.name)
    if previous is not None and cutoff <= previous[0]:
        return 0                                # 保留期被调大或当天已经跑过：没有新过期的数据
    if previous is None:
        cursor, start = 0, min(lower, cutoff)
    else:
        cursor, start = previous[1], min(previous[0] - CURSOR_TIME_MARGIN, cutoff)
    ranges = [(start, cutoff)] if windows is None else list(windows(start, cutoff))
    marked = 0
    with conn.cursor() as cur:
        for low, high in ranges:
            cursor, count = _walk(cur, spec, cursor, low, high, now, sleep)
            marked += count
        # 下一轮的起点：本轮区间之后的第一条记录，再往回退一点
        cur.execute(_next_sql(spec), (cursor, cutoff))
        row = cur.fetchone()
    next_id = int(row[0]) if row and row[0] is not None else cursor
    _save_cursor(spec.name, cutoff, max(0, next_id - CURSOR_BACKUP_IDS))
    return marked


def _load_cursor(name: str) -> tuple[datetime, int] | None:
    """上一轮的 (截止时间, 游标 id)。键不存在、被淘汰或内容损坏都返回 None（调用方从头全量走）。"""
    raw = cache.get(CURSOR_KEY.format(name=name))
    if not isinstance(raw, list) or len(raw) != 2:
        return None
    try:
        return parse_dt(raw[0]), int(raw[1])
    except (BizError, TypeError, ValueError):
        return None


def _save_cursor(name: str, through: datetime, cursor: int) -> None:
    cache.set(CURSOR_KEY.format(name=name), [format_dt(through), int(cursor)], CURSOR_TTL)


def _mark_history(cur: Any, now: datetime, sleep: Sleep) -> int:
    """配置历史：只保留最近 CONFIG_HISTORY_KEEP 个版本可查，更早的打标记；当前生效版本除外。"""
    cur.execute(
        "SELECT version_no FROM nginx_config_history WHERE is_deleted = 0 ORDER BY version_no DESC LIMIT 1 OFFSET %s",
        (CONFIG_HISTORY_KEEP - 1,),
    )
    row = cur.fetchone()
    if row is None or row[0] is None:
        return 0                                 # 不足 200 个版本
    return _mark_range(cur, HISTORY_SPEC, 0, int(row[0]), now, sleep)


def _days(key: str, default: int) -> int:
    try:
        return int(get_config(key, default))
    except (TypeError, ValueError):
        return default


def cleanup_all(*, now: datetime | None = None, full: bool | None = None, sleep: Sleep = time.sleep) -> dict[str, int]:
    """system.cleanup_data 的全部工作：按保留期给六类数据打删除标记，返回 {名称: 标记的行数}。

    full 为真时忽略游标、从头全量走一遍；默认每月 1 日为真，给游标兜底（极少数后写入、时间却更早的记录）。
    """
    now = now or timezone.now()
    if full is None:
        full = now.day == 1
    result: dict[str, int] = {}
    result["auth_code_usage"] = mark_in_range(
        connection, USAGE_SPEC, lower=EPOCH, cutoff=now - timedelta(days=_days("log.usage_retention_days", 180)),
        now=now, sleep=sleep,
    )
    result["auth_session"] = mark_in_range(
        connection, SESSION_SPEC, lower=EPOCH, cutoff=now - timedelta(days=_days("log.session_retention_days", 90)),
        now=now, sleep=sleep,
    )
    result["operation_log"] = mark_in_range(
        connection, OPERATION_LOG_SPEC, lower=EPOCH,
        cutoff=now - timedelta(days=_days("log.operation_retention_days", 365)), now=now, sleep=sleep,
    )
    result["app_health_check_healthy"] = mark_with_cursor(
        connection, HEALTHY_SPEC, cutoff=now - timedelta(days=_days("health.record_retention_days", 7)),
        now=now, full=full, sleep=sleep,
    )
    result["app_health_check_unhealthy"] = mark_with_cursor(
        connection, UNHEALTHY_SPEC, cutoff=now - timedelta(days=_days("health.anomaly_retention_days", 180)),
        now=now, full=full, sleep=sleep,
    )
    with connection.cursor() as cur:
        result["nginx_config_history"] = _mark_history(cur, now, sleep)
    logger.info(
        "system.cleanup_data 完成（%s）：%s", "全量复核" if full else "增量",
        "，".join(f"{name}={count}" for name, count in result.items()),
    )
    return result


__all__ = [
    "BATCH_PAUSE",
    "BATCH_SIZE",
    "MarkSpec",
    "cleanup_all",
    "mark_in_range",
    "mark_with_cursor",
]
