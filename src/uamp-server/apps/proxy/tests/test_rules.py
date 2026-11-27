"""代理规则服务：创建、更新、删除与主规则提升、启停、URI 匹配、发布后的状态同步。

走完整校验的创建/更新用 create_rule / update_rule（目标为 10.0.0.x 的 IP 字面量，不解析域名、
不发起网络请求）；需要历史脏数据的场景直接建模型对象。
"""
import pytest

from apps.proxy.models import ProxyRule
from apps.proxy.services.rules import (
    create_rule,
    delete_rule,
    disable_rule,
    effective_primary,
    enable_rule,
    mark_rules_published,
    match_rule,
    name_from_app,
    normalize_uri_path,
    pending_rule_count,
    primary_rule,
    promote_primary,
    sync_rule_status,
    update_rule,
    validate_rule_name,
)
from common.exceptions.errors import BizError

pytestmark = pytest.mark.django_db

BASE = {"target_scheme": "http", "target_host": "10.0.0.11", "target_port": 8081}


# ---------------------------------------------------------------- 名称
class TestRuleName:
    def test_合法名称(self):
        assert validate_rule_name("数据管理系统") == "数据管理系统"
        assert validate_rule_name("a" * 50) == "a" * 50

    def test_非法名称被拒绝(self):
        for value in ("", " " * 4, "a" * 51, "测试 # location", "换\n行", "花{}括号", "尖<>括号"):
            with pytest.raises(BizError) as excinfo:
                validate_rule_name(value)
            assert excinfo.value.code == 10001, value

    def test_主规则名称取自应用名称并清理(self):
        assert name_from_app("数据\n管理系统 # 注释{}") == "数据 管理系统 注释"
        assert len(name_from_app("长" * 80)) <= 50
        assert name_from_app("  ") == "主规则"
        assert name_from_app("###") == "主规则"


# ---------------------------------------------------------------- 创建
class TestCreateRule:
    def test_创建规则为待发布(self, make_app):
        app = make_app()
        rule = create_rule(application_id=app.pk, data={"name": "数据规则", "access_path": "/data", **BASE})
        assert rule.pk and rule.is_active and rule.config_status == "pending" and not rule.is_primary

    def test_重复路径返回30003(self, make_app, make_rule):
        app = make_app()
        make_rule(app, "/data")
        with pytest.raises(BizError) as excinfo:
            create_rule(application_id=app.pk, data={"name": "另一条", "access_path": "/data", **BASE})
        assert excinfo.value.code == 30003
        assert excinfo.value.data["conflicts"][0]["type"] == "duplicate"

    def test_与停用规则同路径也是冲突(self, make_app, make_rule):
        """RULE-004（修订）：停用的规则同样占住路径。"""
        app = make_app()
        make_rule(app, "/report", is_active=False)
        with pytest.raises(BizError) as excinfo:
            create_rule(application_id=app.pk, data={"name": "新的", "access_path": "/report", **BASE})
        assert excinfo.value.code == 30003

    def test_目标不在允许网段返回30005(self, make_app):
        app = make_app()
        with pytest.raises(BizError) as excinfo:
            create_rule(application_id=app.pk,
                        data={"name": "外网", "access_path": "/outer", "target_scheme": "http",
                              "target_host": "8.8.8.8", "target_port": 80})
        assert excinfo.value.code == 30005

    def test_请求头里夹带禁止字样在保存时就被拒绝(self, make_app):
        """请求头的值会写进片段：保存时就渲染自检一遍，问题在表单里暴露，而不是拖到发布。"""
        app = make_app()
        with pytest.raises(BizError) as excinfo:
            create_rule(application_id=app.pk, data={
                "name": "注入", "access_path": "/inject", **BASE,
                "extra_headers": [{"name": "X-Note", "value": "auth_request off"}],
            })
        assert excinfo.value.code == 30006

    def test_应用不存在(self, db):
        with pytest.raises(BizError) as excinfo:
            create_rule(application_id=999999, data={"name": "孤儿", "access_path": "/orphan", **BASE})
        assert excinfo.value.code == 10002


# ---------------------------------------------------------------- 更新与启停
class TestUpdateAndToggle:
    def test_更新写进配置的字段后回到待发布(self, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data")
        ProxyRule.objects.filter(pk=rule.pk).update(config_status="published")
        updated = update_rule(ProxyRule.objects.get(pk=rule.pk), {"read_timeout": 120})
        assert updated.config_status == "pending"

    def test_只改备注不改变发布状态(self, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data")
        ProxyRule.objects.filter(pk=rule.pk).update(config_status="published")
        updated = update_rule(ProxyRule.objects.get(pk=rule.pk), {"remark": "只是备注"})
        assert updated.config_status == "published" and updated.remark == "只是备注"

    def test_更新成冲突路径被拒绝(self, make_app, make_rule):
        app = make_app()
        make_rule(app, "/taken")
        rule = make_rule(app, "/data")
        with pytest.raises(BizError) as excinfo:
            update_rule(rule, {"access_path": "/taken"})
        assert excinfo.value.code == 30003

    def test_停用后状态为disabled(self, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data")
        assert disable_rule(rule).config_status == "disabled"
        assert enable_rule(disable_rule(rule)).config_status == "pending"

    def test_启用时重新做冲突检测(self, make_app, make_rule):
        """/data 停用期间路径被别的规则占住（前缀包含）后，启用要被拦下。"""
        app = make_app()
        rule = make_rule(app, "/data", is_active=False)
        make_rule(app, "/data/sub")
        rule = ProxyRule.objects.get(pk=rule.pk)
        with pytest.raises(BizError) as excinfo:
            enable_rule(rule)
        assert excinfo.value.code == 30003


# ---------------------------------------------------------------- 删除与主规则
class TestDeleteAndPrimary:
    def test_删除后路径可以复用并提升主规则(self, make_app, make_rule):
        app = make_app()
        first = make_rule(app, "/data", is_primary=True)
        second = make_rule(app, "/data-sub", is_primary=False)
        delete_rule(first)
        first.refresh_from_db()
        assert first.is_deleted and first.is_active is False and first.deleted_id == first.pk
        second.refresh_from_db()
        assert second.is_primary is True                      # 剩余规则中 id 最小的提升为主规则
        reused = create_rule(application_id=app.pk, data={"name": "复用", "access_path": "/data", **BASE})
        assert reused.pk != first.pk

    def test_删除唯一规则后应用没有主规则(self, make_app, make_rule):
        app = make_app()
        only = make_rule(app, "/lonely", is_primary=True)
        delete_rule(only)
        assert primary_rule(app.pk) is None and promote_primary(app.pk) is None

    def test_effective_primary_没有标记时取id最小(self, make_app, make_rule):
        app = make_app()
        first = make_rule(app, "/one", is_primary=False)
        make_rule(app, "/two", is_primary=False)
        rules = list(ProxyRule.objects.filter(application=app).order_by("id"))
        assert effective_primary(rules).pk == first.pk


# ---------------------------------------------------------------- URI 匹配
class TestMatchRule:
    def test_最长前缀优先(self, make_app, make_rule):
        app = make_app()
        parent = make_rule(app, "/data")
        child = make_rule(app, "/data/sub")
        assert match_rule("/data/sub/detail").pk == child.pk
        assert match_rule("/data/other").pk == parent.pk
        assert match_rule("/data").pk == parent.pk

    def test_边界与大小写(self, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data")
        assert match_rule("/datax") is None
        assert match_rule("/DATA/") is None                       # 库的排序规则不区分大小写，这里必须区分
        assert match_rule("/data").pk == rule.pk

    def test_查询串与编码路径先归一化(self, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data")
        assert match_rule("/data/list?x=1&y=%2F").pk == rule.pk
        assert match_rule("/data%2Flist").pk == rule.pk
        assert match_rule("//data///list").pk == rule.pk
        assert match_rule("/data/./list").pk == rule.pk
        assert match_rule("/data/../data/list").pk == rule.pk
        assert match_rule("/data/../task/list") is None           # .. 消化后属于别的应用

    def test_停用的规则仍然命中(self, make_app, make_rule):
        """location 还在线上，鉴权必须照样进行；是否放行由鉴权侧看应用启用状态。"""
        app = make_app()
        rule = make_rule(app, "/data", is_active=False)
        assert match_rule("/data/x").pk == rule.pk

    def test_已删除的规则不再命中(self, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data")
        delete_rule(rule)
        assert match_rule("/data") is None

    def test_归一化函数本身(self):
        assert normalize_uri_path("/data/api?x=1") == "/data/api"
        assert normalize_uri_path("//a//b/../c/") == "/a/c"            # 空段被合并，末尾斜杠不保留
        assert normalize_uri_path("/../..") == "/"
        assert normalize_uri_path("/data%2Fx") == "/data/x"            # 百分号先解码再按斜杠分段


# ---------------------------------------------------------------- 发布后的状态同步
class TestStatusSync:
    def test_参与生成的规则全部置为已发布(self, make_app, make_rule):
        app = make_app()
        active = make_rule(app, "/data")
        inactive = make_rule(app, "/off", is_active=False)
        assert pending_rule_count() >= 1
        assert mark_rules_published() >= 1
        active.refresh_from_db()
        assert active.config_status == "published"
        inactive.refresh_from_db()
        assert inactive.config_status == "disabled"
        assert pending_rule_count() == 0

    def test_回滚对账(self, make_app, make_rule):
        """线上内容只含 /stable 的块：一致的规则保持已发布，线上没有的规则回到待发布。"""
        from apps.proxy.services.config import render_content
        from apps.proxy.services.rules import render_current

        app = make_app()
        changed = make_rule(app, "/data")
        stable = make_rule(app, "/stable")
        mark_rules_published()
        live = render_content([stable], {stable.application_id: app.code}, version_no=1, generated_at="live")
        assert live != render_current()
        sync_rule_status(live)
        changed.refresh_from_db()
        stable.refresh_from_db()
        assert changed.config_status == "pending"
        assert stable.config_status == "published"

    def test_回滚对账失败时保守处理(self, make_app, make_rule, monkeypatch):
        """渲染不出来（例如目标已不在白名单）：启用中的规则全部回到待发布。"""
        from apps.proxy.services import rules as rules_module

        app = make_app()
        rule = make_rule(app, "/data")
        mark_rules_published()
        monkeypatch.setattr(rules_module, "render_current", lambda: (_ for _ in ()).throw(ValueError("白名单变了")))
        sync_rule_status("# 只有注释的占位片段\n")
        rule.refresh_from_db()
        assert rule.config_status == "pending"
