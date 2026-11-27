"""工作台的测试：nginx 摘要与告警的拼装、overview 的容错（单个数据源出错不影响整体）与接口。

数据源全部注入替身（overview(sources=...)），不导入其他模块的服务，也不经过 Redis。
"""
from __future__ import annotations

import pytest

import apps.system.services.dashboard as dashboard
from conftest import api_url

pytestmark = pytest.mark.django_db

NGINX_OK = {"reachable": True, "running": True, "pending_changes": 0, "drifted": False, "current_version": 5}


def sources(**overrides) -> dict:
    base = {
        "apps": lambda: {"total": 8, "active": 6, "unhealthy": 1, "unknown": 1},
        "auth_codes": lambda: {"total": 20, "active": 15, "disabled": 3, "expiring_7d": 2},
        "nginx_status": lambda: dict(NGINX_OK, pending_changes=1),
        "recent_publishes": lambda: [{"version_no": 6, "status": "success"}],
        "apps_health": lambda: {
            "generated_at": "2026-11-27 09:00:00", "stale": False, "summary": {"unhealthy": 1},
            "apps": [{"app_code": "SICK", "status": "unhealthy"}, {"app_code": "OK", "status": "healthy"}],
        },
        "collect_alerts": lambda: [
            {"level": "warning", "code": "health.stale", "app_code": "OLD", "message": "检查结果过期"},
        ],
    }
    base.update(overrides)
    return base


# ------------------------------------------------------------------ nginx 摘要与告警
def test_nginx_summary_keeps_only_the_five_fields():
    summary = dashboard.nginx_summary({"reachable": 1, "running": True, "pending_changes": "3", "drifted": False,
                                       "current_version": 7, "extra": "x"})
    assert summary == {"reachable": True, "running": True, "pending_changes": 3, "drifted": False, "current_version": 7}
    assert dashboard.nginx_summary({}) == {"reachable": False, "running": False, "pending_changes": 0, "drifted": False,
                                           "current_version": None}


def test_nginx_alerts_for_the_agent_and_the_daemon():
    assert [a["code"] for a in dashboard.nginx_alerts({"reachable": False, "running": False}, [])] == [
        "nginx.agent_unreachable",
    ]                                                                        # Agent 不可达：只报这一条
    status = {"reachable": True, "running": False, "pending_changes": 0, "drifted": False}
    assert [a["code"] for a in dashboard.nginx_alerts(status, [])] == ["nginx.not_running"]


def test_nginx_alerts_for_drift_pending_and_failed_publish():
    status = {"reachable": True, "running": True, "pending_changes": 2, "drifted": True}
    assert [(a["level"], a["code"]) for a in dashboard.nginx_alerts(status, [])] == [
        ("warning", "nginx.drifted"), ("info", "nginx.pending_changes"),
    ]
    publishes = [{
        "version_no": 12, "status": "failed", "rolled_back": True, "error_message": "line 3\nbad directive\nmore",
    }]
    alerts = dashboard.nginx_alerts(dict(NGINX_OK), publishes)
    failed = next(a for a in alerts if a["code"] == "nginx.publish_failed")
    assert failed["level"] == "error"
    assert "v12" in failed["message"] and "已恢复上一版本" in failed["message"] and "line 3" in failed["message"]
    assert dashboard.nginx_alerts(dict(NGINX_OK), []) == []


# ------------------------------------------------------------------ overview 的拼装与容错
def test_overview_merges_sources_and_sorts_alerts():
    result = dashboard.overview(sources=sources())
    assert set(result) == {"apps", "auth_codes", "nginx", "recent_publishes", "unhealthy_apps", "alerts"}
    assert result["apps"] == {"total": 8, "active": 6, "unhealthy": 1, "unknown": 1}
    assert result["nginx"]["pending_changes"] == 1 and result["nginx"]["reachable"] is True
    assert [app["app_code"] for app in result["unhealthy_apps"]] == ["SICK"]     # 只挑异常的应用
    # 告警稳定排序：错误在前，其次警告，最后提示
    assert [a["code"] for a in result["alerts"]] == ["health.stale", "nginx.pending_changes"]


def test_overview_defaults_when_sources_return_none():
    result = dashboard.overview(sources=sources(apps=lambda: None, auth_codes=lambda: None))
    assert result["apps"] == {"total": 0, "active": 0, "unhealthy": 0, "unknown": 0}
    assert result["auth_codes"]["total"] == 0


def test_overview_isolates_a_failing_source():
    def boom():
        raise RuntimeError("db down")

    result = dashboard.overview(sources=sources(apps=boom))
    assert result["apps"] == {"total": 0, "active": 0, "unhealthy": 0, "unknown": 0}   # 默认值顶上
    partial = next(a for a in result["alerts"] if a["code"] == "dashboard.partial")
    assert partial["level"] == "warning" and "应用统计" in partial["message"]
    assert [a["code"] for a in result["alerts"] if a["code"] == "dashboard.partial"] == ["dashboard.partial"]


def test_overview_skips_nginx_alerts_when_status_is_unavailable():
    def boom():
        raise RuntimeError("agent down")

    result = dashboard.overview(sources=sources(nginx_status=boom))
    assert result["nginx"]["reachable"] is False and result["nginx"]["current_version"] is None
    assert not [a for a in result["alerts"] if a["code"].startswith("nginx.")]   # 状态取不到：不下 Nginx 的告警
    assert any(a["code"] == "dashboard.partial" and "Nginx 状态" in a["message"] for a in result["alerts"])


def test_overview_tolerates_a_dictless_nginx_status():
    result = dashboard.overview(sources=sources(nginx_status=lambda: None))
    assert result["nginx"]["pending_changes"] == 0                              # 数据源给了 None 也不抛异常


# ------------------------------------------------------------------ 接口
def test_dashboard_api(admin_client, monkeypatch):
    monkeypatch.setattr(dashboard, "default_sources", lambda: sources())
    resp = admin_client.get(api_url("dashboard/overview/"))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert set(data) == {"apps", "auth_codes", "nginx", "recent_publishes", "unhealthy_apps", "alerts"}
    assert (data["nginx"]["reachable"], data["nginx"]["current_version"]) == (True, 5)
    assert data["unhealthy_apps"][0]["app_code"] == "SICK"
    assert data["alerts"][0]["code"] == "health.stale"
