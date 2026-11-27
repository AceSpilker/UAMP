"""audit 的 Celery 任务：访问日志采集（每 30 秒）、访问日志到期打标记（每日 03:20）。

调度表在 config/settings/base.py。
"""
from __future__ import annotations

from celery import shared_task

from apps.audit.services import mark_access_log, ship_once


@shared_task(name="audit.ship_access_log")
def ship_access_log() -> dict[str, int | bool]:
    """增量采集 Nginx 访问日志：以数据库里的位点为准，重复执行、任务中途失败都不会重复入库或丢失。"""
    return ship_once()


@shared_task(name="audit.mark_access_log")
def mark_expired_access_log(full: bool | None = None) -> dict[str, object]:
    """给过了保留期的访问日志打删除标记（按月分区、每批 5000 行，只 UPDATE 不删行）。"""
    return mark_access_log(full=full)
