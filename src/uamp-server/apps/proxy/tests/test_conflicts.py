"""冲突检测：路径格式与保留路径、完全重复与前缀包含、冲突状态同步。

冲突检测覆盖全部未删除的规则（停用的规则同样占住访问路径），与模型唯一索引 (access_path, deleted_id)
的约束一致：同一路径在表里只能有一条未删除行。
"""
import pytest

from apps.proxy.models import ProxyRule
from apps.proxy.services.conflicts import (
    all_conflicts,
    check_conflicts,
    conflict_error,
    same_target_hint,
    sync_conflict_status,
    validate_path,
)
from common.exceptions.errors import BizError, param_error

pytestmark = pytest.mark.django_db


def conflict_of(access_path: str, **kwargs) -> dict | None:
    found = check_conflicts(access_path, **kwargs)
    return found[0] if found else None


# ---------------------------------------------------------------- 路径格式与保留路径（RULE-001 / RULE-002）
class TestValidatePath:
    def test_合法路径(self):
        assert validate_path("/data") == "/data"
        assert validate_path(" /data-9 ") == "/data-9"
        assert validate_path("/a") == "/a"
        assert validate_path("/" + "a" * 62) == "/" + "a" * 62      # 63 个字符（含 /）

    def test_格式非法返回30002(self):
        for value in ("/Data", "/my_app", "/a/b", "/data-", "/a" * 63, "", "data", "/"):
            with pytest.raises(BizError) as excinfo:
                validate_path(value)
            assert excinfo.value.code == 30002, value

    def test_保留路径返回30004且不区分大小写(self):
        for value in ("/admin", "/Admin", "/API", "/static", "/portal", "/_uamp", "/healthz", "/readyz",
                      "/favicon.ico", "/robots.txt"):
            with pytest.raises(BizError) as excinfo:
                validate_path(value)
            assert excinfo.value.code == 30004, value

    def test_参数里追加的保留路径同样被拒绝(self, monkeypatch):
        from apps.proxy.services import conflicts

        monkeypatch.setattr(conflicts, "reserved_paths", lambda: ("/docs",))
        with pytest.raises(BizError) as excinfo:
            validate_path("/docs")
        assert excinfo.value.code == 30004


# ---------------------------------------------------------------- 冲突检测
class TestCheckConflicts:
    def test_与启用规则完全重复(self, make_app, make_rule):
        app = make_app()
        existing = make_rule(app, "/data")
        found = conflict_of("/data")
        assert found is not None and found["type"] == "duplicate"
        assert found["rule_id"] == existing.pk and "「规则" in found["message"]

    def test_与停用规则同路径也是冲突(self, make_app, make_rule):
        """RULE-004（修订）：冲突检测一律覆盖全部未删除的规则。"""
        app = make_app()
        disabled = make_rule(app, "/report", is_active=False)
        found = conflict_of("/report")
        assert found is not None and found["type"] == "duplicate"
        assert found["rule_id"] == disabled.pk

    def test_与停用规则互为前缀也是冲突(self, make_app, make_rule):
        """合法路径都是单段：前缀冲突只出现在"入参合法、库里已有脏数据多段路径"的场景（兜住历史数据）。"""
        app = make_app()
        disabled = make_rule(app, "/data/sub", is_active=False)
        found = conflict_of("/data")
        assert found is not None and found["type"] == "prefix"
        assert found["rule_id"] == disabled.pk

    def test_前缀以斜杠为边界(self, make_app, make_rule):
        app = make_app()
        make_rule(app, "/data/sub")                                # 库里的脏数据：多段路径
        assert conflict_of("/data")["type"] == "prefix"
        assert conflict_of("/datax") is None                       # /datax 不是 /data 的子路径
        assert conflict_of("/dat") is None                         # /dat 也不是
        assert conflict_of("/data/sub")["type"] == "invalid"       # 多段路径本身格式非法

    def test_格式与保留路径作为冲突类型返回(self):
        assert conflict_of("/Data")["type"] == "invalid"
        assert conflict_of("/admin")["type"] == "reserved"

    def test_exclude_id_排除自己(self, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data")
        assert conflict_of("/data", exclude_id=rule.pk) is None
        assert conflict_of("/data") is not None

    def test_active_only_只与启用的规则比前缀(self, make_app, make_rule):
        app = make_app()
        make_rule(app, "/data/sub", is_active=False)               # 库里的脏数据：停用的多段路径
        assert check_conflicts("/data", active_only=False)         # 默认：停用规则同样占住路径
        assert check_conflicts("/data", active_only=True) == []

    def test_前缀冲突双向判定(self, make_app, make_rule):
        app = make_app()
        make_rule(app, "/data/sub")
        found = conflict_of("/data")
        assert found is not None and found["type"] == "prefix"


# ---------------------------------------------------------------- 冲突错误与同目标提示
class TestConflictErrorAndHint:
    def test_conflict_error_携带冲突清单与说明(self, make_app, make_rule):
        app = make_app()
        make_rule(app, "/data")
        conflicts = check_conflicts("/data")
        error = conflict_error(conflicts)
        assert isinstance(error, BizError) and error.code == 30003
        assert error.data["conflicts"] == conflicts and "重复" in error.data["detail"]

    def test_同目标只是提示不阻止(self, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data", target_host="10.0.0.5", target_port=8081)
        hint = same_target_hint("10.0.0.5", 8081)
        assert hint is not None and hint["rule_id"] == rule.pk and "指向同一目标" in hint["message"]
        assert same_target_hint("10.0.0.99") is None
        assert same_target_hint("10.0.0.5", 8081, exclude_id=rule.pk) is None


# ---------------------------------------------------------------- 全量冲突与状态同步
class TestAllConflictsAndSync:
    def test_全量检测找出互为前缀的规则(self, make_app, make_rule):
        app = make_app()
        parent = make_rule(app, "/data")
        child = make_rule(app, "/data/sub")
        found = {(item["rule_id"], item["type"]) for item in all_conflicts()}
        assert (parent.pk, "prefix") in found and (child.pk, "prefix") in found

    def test_同步把冲突规则标记为conflict(self, make_app, make_rule):
        app = make_app()
        parent = make_rule(app, "/data")
        child = make_rule(app, "/data/sub")
        conflicts = sync_conflict_status()
        assert conflicts
        parent.refresh_from_db()
        child.refresh_from_db()
        assert parent.config_status == "conflict" and child.config_status == "conflict"

        # 冲突解除（子规则删除后父规则不再有前缀对手）：恢复为待发布。停用不算解除——停用规则同样占住路径
        child.delete()
        sync_conflict_status()
        parent.refresh_from_db()
        assert parent.config_status == "pending"

    def test_停用规则之间的冲突同样被检测但不标记(self, make_app, make_rule):
        """全量检测覆盖全部未删除规则（不看启用状态）；只有启用中的规则参与生成，才需要 conflict 标记。"""
        app = make_app()
        parent = make_rule(app, "/data", is_active=False)
        child = make_rule(app, "/data/sub", is_active=False)
        found = {(item["rule_id"], item["type"]) for item in all_conflicts()}
        assert (parent.pk, "prefix") in found and (child.pk, "prefix") in found
        sync_conflict_status()
        parent.refresh_from_db()
        child.refresh_from_db()
        assert parent.config_status == "disabled" and child.config_status == "disabled"

    def test_重新启用不会撞上别的规则(self, make_app, make_rule):
        """RULE-004A：停用的 /report 占住路径，别的规则进不来；路径清空后重新启用成功。"""
        from apps.proxy.services.rules import create_rule, enable_rule

        app = make_app()
        disabled = make_rule(app, "/report", is_active=False)
        with pytest.raises(BizError) as excinfo:
            create_rule(application_id=app.pk,
                        data={"name": "新的报表", "access_path": "/report", "target_scheme": "http",
                              "target_host": "10.0.0.11", "target_port": 8081})
        assert excinfo.value.code == 30003
        assert ProxyRule.objects.filter(access_path="/report").count() == 1     # 冲突的规则没有保存成功
        enabled = enable_rule(ProxyRule.objects.get(pk=disabled.pk))
        assert enabled.is_active and enabled.config_status == "pending"


# ---------------------------------------------------------------- 错误形态
def test_param_error_是字段级错误():
    error = param_error("access_path", "必填")                     # param_error 是构造器：返回 BizError
    assert isinstance(error, BizError) and error.code == 10001
    assert error.data["errors"] == [{"field": "access_path", "message": "必填"}]
