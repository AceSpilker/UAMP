"""图标探测的定时任务。

- application.probe_app_icons：每天 03:40 重新探测一次。只针对探测得到的图标（icon_source = auto）、并且应用打开了
  "图标变化时自动更新"；可以在系统参数 app.icon_daily_probe_enabled 里整体关掉。
  图标真的变了才记一条操作日志，操作人为系统。
- application.probe_app_icon：探测单个应用（供其他任务或命令派发）。

两个任务都调用同一个服务（services/icon_probe.py），自身不做任何网络请求。
"""
from __future__ import annotations

import logging

from celery import shared_task

from apps.system.services import get_config
from common.logging import log_event

from .models import Application
from .services.icon_probe import STATUS_OK, STATUS_UNREACHABLE, probe_app_icon

logger = logging.getLogger("uamp.app")


def _log_changed(app: Application) -> None:
    """每日重探测时只有图标真的变了才记日志；操作人记为系统（admin_id 为空）。"""
    from apps.audit.services import write_operation_log  # 监控日志组提供

    write_operation_log(
        module="app", action="app.icon.probe", username="system", target_type="app", target_id=app.pk,
        description=f"每日探测：应用 {app.code} 的图标已更新",
    )


@shared_task(name="application.probe_app_icons")
def probe_app_icons() -> dict:
    """每天重新探测一遍图标。单个应用失败不影响其他应用；返回统计 {skipped, checked, changed, failed}。"""
    stats = {"skipped": 0, "checked": 0, "changed": 0, "failed": 0}
    if not get_config("app.icon_daily_probe_enabled", True):
        stats["skipped"] = 1
        return stats
    apps = list(Application.objects.filter(is_active=True, icon_auto_refresh=True, icon_source="auto"))
    for app in apps:
        try:
            result = probe_app_icon(app)
        except Exception as exc:
            stats["failed"] += 1
            log_event(logger, logging.WARNING, f"每日图标探测失败: 应用 #{app.pk}", app_code=app.code, error=str(exc))
            continue
        stats["checked"] += 1
        if result.get("status") == STATUS_OK:
            stats["changed"] += 1
            _log_changed(app)
        elif result.get("status") == STATUS_UNREACHABLE:
            stats["failed"] += 1
    log_event(logger, logging.INFO, "每日图标探测完成", **stats)
    return stats


@shared_task(name="application.probe_app_icon")
def probe_app_icon_task(app_id: int) -> dict | None:
    """探测单个应用的图标；应用不存在（或已删除）时返回 None。"""
    app = Application.objects.filter(pk=app_id).first()
    if app is None:
        return None
    return probe_app_icon(app)


__all__ = ["probe_app_icon_task", "probe_app_icons"]
