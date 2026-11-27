"""访问日志到期打标记（Celery 任务 audit.mark_access_log，每日 03:20）。

过了保留期（log.access_retention_days）的访问日志只打删除标记，不删行、不删分区：运行账号没有 DELETE /
DROP 权限，这是"平台里只有逻辑删除"的保证。执行期间采集任务照常写入。

分批方式与游标见 apps/system/services/cleanup.py 的模块说明：按主键范围每批 5000 行；语句里带上月份
区间的日期字面量，MySQL 只扫涉及的那个月分区。
"""
from __future__ import annotations

import logging
from datetime import datetime, time, timedelta

from django.db import connection
from django.utils import timezone

from apps.system.services.cleanup import MarkSpec, mark_with_cursor
from apps.system.services.config import get_config
from apps.system.services.partitions import list_partitions, month_ranges

from ..models import Checkpoint
from .checkpoints import ACCESS_LOG_CHECKPOINT

logger = logging.getLogger("uamp.audit")

ACCESS_LOG_SPEC = MarkSpec("access_log", "access_log", "request_time")
FILE_RETENTION_DAYS = 4       # 日志文件保留 3 天：首次采集会把当时文件里已有的日志（最多 3 天前）读进来


def earliest_start(cutoff: datetime) -> datetime:
    """全量复核的时间下界：访问日志最早可能的月份（取整到月初）。

    两个来源取更早的一个：最早的月份分区的下界；采集位点行的创建月份（第一批日志不早于它前几天）。
    都取不到（还没有任何访问日志）时返回 cutoff 所在月份的月初。
    """
    candidates: list[datetime] = []
    bounds = [item["upper_bound"] for item in list_partitions() if not item["tail"] and item["upper_bound"]]
    if bounds:
        earliest = datetime.combine(min(bounds), time.min) - timedelta(days=1)
        candidates.append(earliest.replace(day=1))
    created = Checkpoint.objects.filter(name=ACCESS_LOG_CHECKPOINT).values_list("created_at", flat=True).first()
    if created is not None:
        candidates.append((created - timedelta(days=FILE_RETENTION_DAYS)).replace(day=1))
    return min(candidates) if candidates else cutoff.replace(day=1)


def _days() -> int:
    try:
        return int(get_config("log.access_retention_days", 90))
    except (TypeError, ValueError):
        return 90


def mark_access_log(*, now: datetime | None = None, full: bool | None = None) -> dict[str, object]:
    """给 request_time 早于"现在 − 保留期"的访问日志打删除标记。返回 {cutoff, marked, full}。

    full 为真时忽略游标从头全量走；默认每月 1 日为真。
    """
    now = now or timezone.now()
    cutoff = now - timedelta(days=_days())
    if full is None:
        full = now.day == 1
    marked = mark_with_cursor(
        connection, ACCESS_LOG_SPEC, cutoff=cutoff, now=now, lower=earliest_start(cutoff), windows=month_ranges,
        full=full,
    )
    logger.info(
        "audit.mark_access_log（%s）：%s 之前的访问日志打删除标记 %d 行", "全量复核" if full else "增量",
        cutoff.strftime("%Y-%m-%d %H:%M:%S"), marked,
    )
    return {"cutoff": cutoff.strftime("%Y-%m-%d %H:%M:%S"), "marked": marked, "full": bool(full)}


__all__ = ["ACCESS_LOG_SPEC", "earliest_start", "mark_access_log"]
