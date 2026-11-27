"""工作台概览：把应用、授权码、Nginx、健康检查四个方面的数据汇成一个响应，并合并告警。

各模块的数据都取自它们自己的服务（别的组实现），在这里延迟导入；单个模块出错不影响整个工作台：
记日志、用默认值顶上，并在告警里说明哪一项暂时不可用。
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Any

logger = logging.getLogger("uamp.system")

ALERT_ORDER = {"error": 0, "warning": 1, "info": 2}
APPS_DEFAULT: dict[str, Any] = {"total": 0, "active": 0, "unhealthy": 0, "unknown": 0}
AUTH_CODES_DEFAULT: dict[str, Any] = {"total": 0, "active": 0, "disabled": 0, "expiring_7d": 0}
NGINX_KEYS: dict[str, Any] = {
    "reachable": False, "running": False, "pending_changes": 0, "drifted": False, "current_version": None,
}
HEALTH_DEFAULT: dict[str, Any] = {"generated_at": None, "stale": False, "summary": {}, "apps": []}

# 数据源：名字 → 取数的函数。测试可以注入替身。
Sources = dict[str, Callable[[], Any]]


def default_sources() -> Sources:
    """各模块的服务。全部延迟导入：本模块导入时不依赖别组的文件是否已经存在。"""
    from apps.application.services import dashboard_stats as app_stats
    from apps.authorization.services import dashboard_stats as auth_stats
    from apps.monitor.services import apps_health, collect_alerts
    from apps.nginx_manager.services import nginx_status, recent_publishes

    return {
        "apps": app_stats,
        "auth_codes": auth_stats,
        "nginx_status": lambda: nginx_status(),
        "recent_publishes": lambda: recent_publishes(5),
        "apps_health": apps_health,
        "collect_alerts": collect_alerts,
    }


def nginx_summary(status: dict[str, Any]) -> dict[str, Any]:
    """工作台只需要 Nginx 状态里的五项。"""
    return {
        "reachable": bool(status.get("reachable")),
        "running": bool(status.get("running")),
        "pending_changes": int(status.get("pending_changes") or 0),
        "drifted": bool(status.get("drifted")),
        "current_version": status.get("current_version"),
    }


def nginx_alerts(status: dict[str, Any], publishes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Nginx 相关的告警：Agent 不可达、Nginx 未运行、配置漂移、待发布变更、最近一次发布失败。"""
    alerts: list[dict[str, Any]] = []
    if not status.get("reachable"):
        alerts.append({
            "level": "error", "code": "nginx.agent_unreachable", "app_code": None,
            "message": "Nginx Agent 不可达：无法发布配置与查看运行状态，不影响用户访问",
        })
    elif not status.get("running"):
        alerts.append({
            "level": "error", "code": "nginx.not_running", "app_code": None, "message": "Nginx 未运行：平台入口不可用",
        })
    if status.get("drifted"):
        alerts.append({
            "level": "warning", "code": "nginx.drifted", "app_code": None,
            "message": "配置漂移：线上片段与当前生效版本不一致（有人手工改过文件），下次发布会覆盖",
        })
    pending = int(status.get("pending_changes") or 0)
    if pending:
        alerts.append({
            "level": "info", "code": "nginx.pending_changes", "app_code": None,
            "message": f"有 {pending} 条规则变更待发布",
        })
    latest = publishes[0] if publishes else None
    if latest and latest.get("status") == "failed":
        rolled_back = "，已恢复上一版本" if latest.get("rolled_back") else ""
        reason = str(latest.get("error_message") or "").strip().splitlines()
        detail = f"：{reason[0][:120]}" if reason else ""
        alerts.append({
            "level": "error", "code": "nginx.publish_failed", "app_code": None,
            "message": f"最近一次发布（v{latest.get('version_no')}）失败{rolled_back}{detail}",
        })
    return alerts


def _call(source: Callable[[], Any], label: str, default: Any, alerts: list[dict[str, Any]]) -> tuple[bool, Any]:
    """取一项数据源。出错时不向上抛：记日志、返回 (False, 默认值)，并补一条告警。"""
    try:
        value = source()
    except Exception:
        logger.exception("工作台：%s暂时不可用", label)
        alerts.append({
            "level": "warning", "code": "dashboard.partial", "app_code": None,
            "message": f"{label}暂时不可用，请查看应用日志",
        })
        return False, default
    return True, (default if value is None else value)


def overview(*, sources: Sources | None = None) -> dict[str, Any]:
    """GET /dashboard/overview/ 的数据（契约第 10 节 Dashboard）。"""
    sources = sources or default_sources()
    alerts: list[dict[str, Any]] = []
    _ok, health = _call(sources["apps_health"], "健康检查", dict(HEALTH_DEFAULT), alerts)
    nginx_ok, raw_status = _call(sources["nginx_status"], "Nginx 状态", dict(NGINX_KEYS), alerts)
    _ok, publishes = _call(sources["recent_publishes"], "最近发布", [], alerts)
    _ok, apps = _call(sources["apps"], "应用统计", {}, alerts)
    _ok, auth_codes = _call(sources["auth_codes"], "授权码统计", {}, alerts)
    nginx = nginx_summary(raw_status if isinstance(raw_status, dict) else {})
    _ok, own_alerts = _call(sources["collect_alerts"], "告警", [], alerts)
    alerts.extend(own_alerts or [])
    if nginx_ok:
        alerts.extend(nginx_alerts(nginx, publishes or []))
    # 稳定排序：错误在前，其次警告，最后提示；同级保持各自的先后
    alerts.sort(key=lambda item: ALERT_ORDER.get(item.get("level"), 3))
    return {
        "apps": {**APPS_DEFAULT, **(apps or {})},
        "auth_codes": {**AUTH_CODES_DEFAULT, **(auth_codes or {})},
        "nginx": nginx,
        "recent_publishes": publishes or [],
        "unhealthy_apps": [item for item in health.get("apps", []) if item.get("status") == "unhealthy"],
        "alerts": alerts,
    }


__all__ = ["default_sources", "nginx_alerts", "nginx_summary", "overview"]
