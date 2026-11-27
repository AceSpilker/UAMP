"""应用服务与接口：新增（连同主规则）、编辑、删除、启停、主规则映射、删除确认框的影响范围统计。

联网动作已由 tests/conftest.py 关掉（RUN_SAVE_PROBES = False）；删除确认框需要的授权码统计来自
认证授权组的服务，测试里替换成固定返回值，不依赖它的实现进度。
"""
import pytest

from apps.application.models import Application
from apps.application.services import (
    app_code_stats,
    create_app,
    delete_app,
    disable_app,
    enable_app,
    primary_map,
    update_app,
)
from apps.proxy.models import ProxyRule
from common.exceptions.errors import BizError

pytestmark = pytest.mark.django_db

RULE = {"access_path": "/data", "target_scheme": "http", "target_host": "10.0.0.11", "target_port": 8081,
        "target_path": "/", "path_mode": "strip"}


def app_payload(**overrides) -> dict:
    payload = {"code": "DATA_SYS", "name": "数据管理系统", "description": "业务数据", "rule": dict(RULE)}
    payload.update(overrides)
    return payload


# ---------------------------------------------------------------- 新增
class TestCreateApp:
    def test_应用与主规则一起创建(self, db):
        result = create_app(app_payload())
        app, rule = result["app"], result["rule"]
        assert app.pk and app.code == "DATA_SYS" and app.health_status == "unknown"
        assert rule.application_id == app.pk and rule.is_primary and rule.config_status == "pending"
        assert result["precheck"]["error"] == "未执行连通性预检"        # 测试里不联网

    def test_编码重复返回30001(self, db):
        create_app(app_payload())
        with pytest.raises(BizError) as excinfo:
            create_app(app_payload(code="data_sys", name="另一个"))
        assert excinfo.value.code == 30001

    def test_已删除应用的编码仍然占用(self, db):
        result = create_app(app_payload(code="GONE_SYS"))
        delete_app(result["app"])
        with pytest.raises(BizError) as excinfo:
            create_app(app_payload(code="GONE_SYS", name="顶替者"))
        assert excinfo.value.code == 30001

    def test_缺少编码返回参数错误(self, db):
        with pytest.raises(BizError) as excinfo:
            create_app(app_payload(code=""))
        assert excinfo.value.code == 10001

    def test_主规则的校验与单独新增一致(self, db, make_app, make_rule):
        other = make_app()
        make_rule(other, "/data")
        with pytest.raises(BizError) as excinfo:
            create_app(app_payload(code="CLASH_SYS", name="撞路径"))
        assert excinfo.value.code == 30003


# ---------------------------------------------------------------- 编辑
class TestUpdateApp:
    def test_业务字段更新且编码被忽略(self, db):
        app = create_app(app_payload())["app"]
        updated = update_app(app, app_payload(code="OTHER_SYS", name="新名称", description="新描述"))["app"]
        updated.refresh_from_db()
        assert updated.name == "新名称" and updated.description == "新描述"
        assert updated.code == "DATA_SYS"                              # 编码不可修改

    def test_主规则随应用更新(self, db):
        app = create_app(app_payload())["app"]
        update_app(app, app_payload(rule={**RULE, "target_host": "10.0.0.99", "target_port": 9099}))
        primary = ProxyRule.objects.get(application=app, is_primary=True)
        assert (primary.target_host, primary.target_port) == ("10.0.0.99", 9099)

    def test_规则被删光后按提交的接入信息重建主规则(self, db):
        app = create_app(app_payload())["app"]
        ProxyRule.objects.filter(application=app).delete()             # 逻辑删除全部规则
        result = update_app(app, app_payload(rule=RULE))
        primary = ProxyRule.objects.get(application=app, is_primary=True)
        assert primary.is_active
        # 接入地址从无到有属于"变化"：会触发重新探测，但测试里联网动作被关掉，得到的是未探测标记
        assert result["icon"] == {"status": None, "error": None}

    def test_没带rule时不重建(self, db):
        app = create_app(app_payload())["app"]
        update_app(app, {"name": "只是改名"})
        assert ProxyRule.objects.filter(application=app).count() == 1


# ---------------------------------------------------------------- 删除与启停
class TestDeleteAndToggle:
    def test_删除应用连同规则(self, db):
        app = create_app(app_payload())["app"]
        delete_app(app)
        app.refresh_from_db()
        assert app.is_deleted
        rule = ProxyRule.all_objects.get(application_id=app.pk)
        assert rule.is_deleted and rule.is_active is False

    def test_启用重置健康摘要(self, db, make_app):
        app = make_app(health_status="unhealthy", failed_count=3, last_error="超时")
        refreshed = enable_app(disable_app(app))
        refreshed.refresh_from_db()
        assert refreshed.is_active and refreshed.health_status == "unknown" and refreshed.failed_count == 0

    def test_停用立即生效且规则保留(self, db, make_app, make_rule):
        app = make_app()
        make_rule(app, "/data")
        disable_app(app).refresh_from_db()
        assert app.is_active is False
        assert ProxyRule.objects.filter(application=app, is_active=True).exists()


# ---------------------------------------------------------------- 影响范围与主规则映射
class TestStatsAndPrimaries:
    def test_授权码统计经认证授权组的服务(self, monkeypatch):
        """删除确认框的统计只调用认证授权组的服务（别的组的应用），不直接查它的模型。"""
        from apps.authorization import services as authz

        monkeypatch.setattr(authz, "app_code_stats", lambda app_id: {"code_count": 2, "online_sessions": 3})
        assert app_code_stats(12) == {"code_count": 2, "online_sessions": 3}

    def test_主规则映射没有标记时取id最小(self, make_app, make_rule):
        app = make_app()
        first = make_rule(app, "/one", is_primary=False)
        make_rule(app, "/two", is_primary=False)
        apps = [app]
        assert primary_map(apps)[app.pk].pk == first.pk

    def test_列表接口(self, admin_client, make_app):
        make_app(code="LIST_SYS", name="列表应用")
        resp = admin_client.get("/api/v1/manage/apps/")
        body = resp.json()
        assert resp.status_code == 200 and body["code"] == 0
        assert set(body["data"]) == {"list", "total", "page", "page_size"}
        assert body["data"]["total"] >= 1

    def test_详情接口带影响范围与全部规则(self, admin_client, db, monkeypatch):
        from apps.authorization import services as authz

        monkeypatch.setattr(authz, "app_code_stats", lambda app_id: {"code_count": 2, "online_sessions": 3})
        created = create_app(app_payload())
        resp = admin_client.get(f"/api/v1/manage/apps/{created['app'].pk}/")
        data = resp.json()["data"]
        assert data["code"] == "DATA_SYS" and data["config_status"] == "pending"
        assert data["code_count"] == 2 and data["online_sessions"] == 3
        assert [item["is_primary"] for item in data["rules"]] == [True]

    def test_新增接口返回预检与图标状态(self, admin_client, db):
        resp = admin_client.post("/api/v1/manage/apps/", app_payload(code="API_SYS", name="接口应用"), format="json")
        body = resp.json()
        assert body["code"] == 0 and body["data"]["config_status"] == "pending"
        assert body["data"]["precheck"]["reachable"] is False          # 测试里不联网

    def test_重复编码的接口返回30001(self, admin_client, db):
        create_app(app_payload(code="DUP_SYS"))
        resp = admin_client.post("/api/v1/manage/apps/", app_payload(code="DUP_SYS", name="重复"), format="json")
        assert resp.json()["code"] == 30001

    def test_删除接口记为逻辑删除(self, admin_client, db):
        app = create_app(app_payload(code="DEL_SYS"))["app"]
        resp = admin_client.delete(f"/api/v1/manage/apps/{app.pk}/")
        assert resp.json()["code"] == 0 and resp.json()["data"] is None
        assert Application.all_objects.get(pk=app.pk).is_deleted

    def test_停用接口立即生效(self, admin_client, db):
        app = create_app(app_payload(code="OFF_SYS"))["app"]
        resp = admin_client.post(f"/api/v1/manage/apps/{app.pk}/disable/")
        assert resp.json()["code"] == 0
        app.refresh_from_db()
        assert app.is_active is False
