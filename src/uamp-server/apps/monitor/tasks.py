"""monitor 的 Celery 任务：健康检查的三级调度。调度表与队列路由在 config/settings/base.py。

    monitor.health_tick             beat 每 10 秒投递（default 队列）：到了检查间隔才派发
    monitor.dispatch_health_checks  default 队列：为每个待检应用各投递一个检查任务
    monitor.check_app_health        io 队列：探测单个应用，写记录、更新摘要

任务都是幂等的：重复执行只是多写一条检查记录，状态仍然正确。
"""
from __future__ import annotations

from typing import Any

from celery import shared_task

from apps.monitor.services.health import (
    dispatch_targets,
    due_for_dispatch,
    load_app,
    mark_dispatched,
    mark_dispatching,
    primary_rules,
    run_check,
)
from common import cache
from common.cache import Keys


@shared_task(name="monitor.health_tick")
def health_tick() -> bool:
    """每 10 秒看一眼：距上一次派发已满 health.check_interval_seconds 就投递派发任务。返回这一轮是否派发。"""
    if not due_for_dispatch():
        return False
    dispatch_health_checks.apply_async()          # 先投递成功、再记时刻：投递失败时下一个 tick 会重试
    mark_dispatched()
    return True


@shared_task(name="monitor.dispatch_health_checks")
def dispatch_health_checks() -> dict[str, int]:
    """为每个"启用且参与健康检查"的应用各投递一个检查任务到 io 队列，同时写入"检查中"标记。"""
    app_ids = [int(app.pk) for app in dispatch_targets()]
    mark_dispatching(app_ids)
    for app_id in app_ids:
        check_app_health.apply_async(args=[app_id], queue="io")
    return {"dispatched": len(app_ids)}


@shared_task(name="monitor.check_app_health")
def check_app_health(app_id: int) -> dict[str, Any] | None:
    """探测一个应用。应用已被停用、删除或关闭了健康检查时什么都不做。"""
    try:
        app = load_app(app_id)
        if app is None or not app.is_active or not app.health_enabled:
            return None
        rule = primary_rules([app]).get(app_id)
        if rule is None:
            return None
        result = run_check(app, rule)
        return {
            "status": result.status, "http_status": result.http_status, "latency_ms": result.latency_ms,
            "error": result.error, "checked_at": result.checked_at.strftime("%Y-%m-%d %H:%M:%S"),
        }
    finally:
        cache.delete(Keys.HEALTH_CHECKING.format(app_id=app_id))     # 标记被淘汰只是界面提前回到上一次的结果
