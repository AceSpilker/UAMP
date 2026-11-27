"""system 的 Celery 任务：每日数据清理（03:00）、每月预建访问日志分区（1 日 03:30）。

调度表在 config/settings/base.py。
"""
from __future__ import annotations

from celery import shared_task
from django.db import connection

from apps.system.services.cleanup import cleanup_all
from apps.system.services.partitions import ensure_partitions


@shared_task(name="system.cleanup_data")
def cleanup_data(full: bool | None = None) -> dict[str, int]:
    """按保留期给过期的数据打删除标记（只 UPDATE）。full=True 时忽略游标从头全量走；默认每月 1 日为真。

    手工触发：docker compose exec worker celery -A config call system.cleanup_data
    """
    return cleanup_all(full=full)


@shared_task(name="system.maintain_partitions")
def maintain_partitions() -> dict[str, object]:
    """预建访问日志分区（当前月与未来 3 个月），用运行账号执行（需要 ALTER 权限）。"""
    return ensure_partitions(connection, months=4)
