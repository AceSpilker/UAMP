"""访问日志表的分区维护：列出分区、预建月份分区。

管理命令 partition_maintain 与每月任务 system.maintain_partitions 共用这里的函数，都用运行账号执行
（它有 ALTER 权限）。分区一旦建立就不再删除：到期数据只打删除标记，由 audit.mark_access_log 分批执行。
"""
from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any

from django.db import DatabaseError, connections
from django.utils import timezone

from common.utils.time import next_month

logger = logging.getLogger("uamp.system")

TABLE = "access_log"
TAIL = "pmax"                     # 兜底分区：维护任务失败时日志仍可写入
MAXVALUE = "MAXVALUE"
DEFAULT_MONTHS = 4               # 当前月与未来 3 个月
MAX_MONTHS = 120                  # 任务长期漏跑时一次最多补建 10 年，避免一条 ALTER 过大

# 并发执行（另一个 partition_maintain 刚好建好了同名分区）或元数据锁冲突：不算失败，安静退出
BENIGN_CODES = {1517, 1205, 1213}
BENIGN_MARKERS = ("Duplicate partition name", "duplicate partition")


@dataclass(frozen=True)
class Month:
    """一个月份分区：名字 pYYYYMM，上界是下月 1 日。"""

    first: date

    @property
    def name(self) -> str:
        return f"p{self.first:%Y%m}"

    @property
    def upper(self) -> str:
        following = _add_months(self.first, 1)
        return f"{following:%Y-%m-%d}"


def _connection(using: str | Any | None) -> Any:
    if using is None or isinstance(using, str):
        return connections[using]
    return using                                  # 直接传入 Connection 对象


def _bound(description: Any) -> tuple[date | None, bool]:
    """RANGE COLUMNS 的上界写成 'YYYY-MM-DD'（带引号）；兜底分区是 MAXVALUE。返回 (上界日期, 是否兜底分区)。"""
    text = str(description or "").strip().strip("'\"")
    if text.upper() == MAXVALUE:
        return None, True
    try:
        return date.fromisoformat(text[:10]), False
    except ValueError:
        return None, False


def list_partitions(using: str | Any | None = None) -> list[dict[str, Any]]:
    """access_log 的分区清单，按定义顺序：[{name, upper_bound: date | None, tail: bool, rows: int}]。

    rows 是 information_schema 里的估算行数，只用于人工核对；表还没有分区（迁移 0002 未执行）时返回 []。
    """
    conn = _connection(using)
    sql = (
        "SELECT PARTITION_NAME, PARTITION_DESCRIPTION, TABLE_ROWS FROM information_schema.PARTITIONS "
        "WHERE TABLE_SCHEMA = %s AND TABLE_NAME = %s ORDER BY PARTITION_ORDINAL_POSITION"
    )
    with conn.cursor() as cur:
        cur.execute(sql, (conn.settings_dict["NAME"], TABLE))
        rows = cur.fetchall()
    result = []
    for name, description, table_rows in rows:
        if name is None:                          # 未分区的表只有一行，PARTITION_NAME 为空
            continue
        upper, tail = _bound(description)
        result.append({"name": name, "upper_bound": upper, "tail": tail, "rows": int(table_rows or 0)})
    return result


def _add_months(first: date, count: int) -> date:
    year, month = first.year + (first.month - 1 + count) // 12, (first.month - 1 + count) % 12 + 1
    return date(year, month, 1)


def wanted_months(now: datetime, months: int, existing: list[dict[str, Any]]) -> list[Month]:
    """应当存在的月份分区：从当前月到未来 months - 1 个月；已有分区之后若有断档（任务漏跑），从断档处补起。"""
    total = max(1, min(int(months), MAX_MONTHS))
    current = now.date().replace(day=1)
    first = current
    bounds = [item["upper_bound"] for item in existing if not item["tail"] and item["upper_bound"]]
    if bounds:
        last_covered = max(bounds) - timedelta(days=1)       # 最后一个已有分区覆盖的月份（任意一天）
        first = min(first, last_covered.replace(day=1))
    count = min(MAX_MONTHS, ((current.year - first.year) * 12 + current.month - first.month) + total)
    return [Month(_add_months(first, index)) for index in range(count)]


def _reorganize_sql(missing: list[Month]) -> str:
    """把兜底分区拆开：加入缺失的月份分区，兜底分区始终保留在最后。"""
    parts = [f"  PARTITION {month.name} VALUES LESS THAN ('{month.upper}')" for month in missing]
    parts.append(f"  PARTITION {TAIL} VALUES LESS THAN ({MAXVALUE})")
    return f"ALTER TABLE {TABLE} REORGANIZE PARTITION {TAIL} INTO (\n" + ",\n".join(parts) + "\n)"


def _error_code(exc: Exception) -> int | None:
    return exc.args[0] if exc.args and isinstance(exc.args[0], int) else None


def _benign(exc: Exception) -> bool:
    text = str(exc)
    return _error_code(exc) in BENIGN_CODES or any(marker in text for marker in BENIGN_MARKERS)


def _brief(exc: Exception) -> str:
    text = " ".join(str(exc).split())
    return text[:300] + ("…" if len(text) > 300 else "")


def ensure_partitions(
    connection: Any, months: int = DEFAULT_MONTHS, now: datetime | None = None
) -> dict[str, Any]:
    """预建访问日志的月份分区，可重复执行。

    先读 information_schema 里已有的分区，只补缺失的月份：ALTER … REORGANIZE PARTITION pmax INTO
    (新月份分区…, pmax)。pmax 一直保留；有数据落在 pmax 里时会被归入对应的月份分区。
    返回 {added: [新建的分区名], partitions: [全部分区名], skipped: 未执行的原因（空串表示正常）}。
    """
    now = now or timezone.now()
    existing = list_partitions(connection)
    names = {item["name"] for item in existing}
    if TAIL not in names:
        raise RuntimeError(f"{TABLE} 没有兜底分区 {TAIL}：请确认迁移 0002 已执行")
    missing = [month for month in wanted_months(now, months, existing) if month.name not in names]
    if not missing:
        return {"added": [], "partitions": sorted(names), "skipped": ""}
    try:
        with connection.cursor() as cur:
            cur.execute(_reorganize_sql(missing))
    except DatabaseError as exc:
        if not _benign(exc):
            raise
        # 多半是另一个 partition_maintain（或 beat 的同名任务）抢先执行了同一批分区
        logger.warning("分区维护未执行（另一轮维护可能已完成）：%s", _brief(exc))
        current = sorted(item["name"] for item in list_partitions(connection))
        return {"added": [], "partitions": current, "skipped": _brief(exc)}
    added = [month.name for month in missing]
    logger.info("已预建访问日志分区：%s", "，".join(added))
    return {"added": added, "partitions": sorted(names | set(added)), "skipped": ""}


def month_ranges(start: datetime, end: datetime) -> Iterator[tuple[datetime, datetime]]:
    """把 [start, end) 按自然月切开：区间两端的日期字面量落在同一个月内，MySQL 才能做分区裁剪。"""
    current = start
    while current < end:
        boundary = min(next_month(current), end)
        yield current, boundary
        current = boundary


__all__ = [
    "DEFAULT_MONTHS",
    "TABLE",
    "TAIL",
    "Month",
    "ensure_partitions",
    "list_partitions",
    "month_ranges",
    "wanted_months",
]
