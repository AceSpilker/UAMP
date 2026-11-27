"""配置预览的测试（PUB-004）：变更清单逐条列出新增/修改/移除；连通性预检只针对新增与修改的规则。

services.preview 里的预检函数（check_target）用 monkeypatch 替换，不做真实网络请求；
不可达只产生警告，不阻止预览返回。冲突规则不参与生成（renderable_rules 排除 conflict）。
"""
import pytest

from apps.nginx_manager.services.preview import build_preview

from .conftest import _fragment

pytestmark = pytest.mark.django_db


@pytest.fixture
def precheck_stub(monkeypatch):
    """替换 preview 模块里的 check_target：记录每次调用的目标，返回不可达结果（或抛异常）。"""
    import apps.nginx_manager.services.preview as preview_module

    calls: list[tuple] = []

    def fake(scheme, host, port, path, *args, **kwargs):
        calls.append((scheme, host, int(port), path))
        return {"reachable": False, "status_code": None, "latency_ms": None, "error": "连接被拒绝"}

    monkeypatch.setattr(preview_module, "check_target", fake)
    return calls


class TestBuildPreview:
    def test_预览契约的返回字段(self, db, make_app, make_rule):
        app = make_app(code="DATA_SYS", name="数据系统")
        make_rule(app, "/data", name="数据系统", target_host="10.0.0.11", target_port=8081)
        preview = build_preview()

        assert set(preview.keys()) == {
            "content", "content_hash", "rules_hash", "rule_count", "version_no", "changes", "conflicts", "precheck",
        }
        assert preview["version_no"] == 1 and preview["rule_count"] == 1 and preview["conflicts"] == []

    def test_变更清单逐条列出新增修改移除(self, make_app, make_rule, make_history, precheck_stub):
        """当前版本里有 /data（端口 8081，库里改成 8082 → 修改）与 /legacy（库里已删 → 移除）；
        库里新增 /task（当前版本没有 → 新增）。"""
        app = make_app(code="DATA_SYS", name="数据系统")
        rule = make_rule(app, "/data", name="数据系统", target_host="10.0.0.11", target_port=8082)
        old_content = (
            _fragment("/data", "10.0.0.11", 8081, rule.pk, "数据系统", "DATA_SYS")
            + _fragment("/legacy", "10.0.0.51", 9001, 999, "旧系统", "LEGACY_SYS")
        )
        make_history(version_no=7, is_current=True, content=old_content)
        other = make_app(code="TASK_SYS", name="任务系统")
        added = make_rule(other, "/task", name="任务系统", target_host="10.0.0.13", target_port=8083)

        preview = build_preview()
        changes = preview["changes"]
        by_type = {item["type"]: item for item in changes}

        assert preview["version_no"] == 8                                # 本次发布将得到的序号
        assert sorted(item["type"] for item in changes) == ["added", "modified", "removed"]
        assert by_type["added"]["access_path"] == "/task" and by_type["added"]["rule_id"] == added.pk
        assert by_type["removed"]["access_path"] == "/legacy" and by_type["removed"]["rule_id"] == 999
        modified_fields = {item["name"]: item for item in by_type["modified"]["fields"]}
        assert by_type["modified"]["access_path"] == "/data"
        assert modified_fields["target_port"]["old"] == 8081 and modified_fields["target_port"]["new"] == 8082

    def test_预检只针对新增与修改的规则(self, make_app, make_rule, make_history, precheck_stub):
        """移除的规则不做预检；预检按规则的目标发起（scheme, host, port, path）。"""
        app = make_app(code="DATA_SYS", name="数据系统")
        rule = make_rule(app, "/data", name="数据系统", target_host="10.0.0.11", target_port=8082)
        old_content = (
            _fragment("/data", "10.0.0.11", 8081, rule.pk, "数据系统", "DATA_SYS")
            + _fragment("/legacy", "10.0.0.51", 9001, 999, "旧系统", "LEGACY_SYS")
        )
        make_history(version_no=7, is_current=True, content=old_content)
        other = make_app(code="TASK_SYS", name="任务系统")
        make_rule(other, "/task", name="任务系统", target_host="10.0.0.13", target_port=8083)

        preview = build_preview()

        assert len(preview["precheck"]) == 2                             # 只有新增 /task 与修改 /data
        assert sorted(item["access_path"] for item in preview["precheck"]) == ["/data", "/task"]
        hosts = {item[1] for item in precheck_stub}
        assert hosts == {"10.0.0.11", "10.0.0.13"}

    def test_不可达只警告不阻止预览(self, make_app, make_rule, precheck_stub):
        """预检全部不可达：结果写入 precheck（reachable=False + error），build_preview 正常返回。"""
        app = make_app(code="WARN_SYS", name="告警应用")
        make_rule(app, "/warn", name="告警应用", target_host="10.0.0.99", target_port=8099)

        preview = build_preview()

        assert preview["changes"][0]["type"] == "added"
        entry = preview["precheck"][0]
        assert entry["reachable"] is False and "连接被拒绝" in entry["error"]
        assert entry["app_code"] == "WARN_SYS"

    def test_预检抛异常同样不打断预览(self, make_app, make_rule, monkeypatch):
        import apps.nginx_manager.services.preview as preview_module

        def boom(*_args, **_kwargs):
            raise RuntimeError("预检进程炸了")

        monkeypatch.setattr(preview_module, "check_target", boom)
        app = make_app(code="BOOM_SYS", name="炸裂应用")
        make_rule(app, "/boom", name="炸裂应用")

        preview = build_preview()
        entry = preview["precheck"][0]
        assert entry["reachable"] is False and "预检失败" in entry["error"]


class TestConflictRulesExcluded:
    def test_冲突规则不参与生成与预检(self, make_app, make_rule, precheck_stub):
        """/dup 与 /dup/x 互为前缀（后者还是非法多段）→ 全部冲突检测把它们标记 conflict →
        不进片段、不做预检（同路径重复因唯一索引建不出来，冲突在库里只会来自格式与前缀）。"""
        first = make_app(code="DUP_A", name="重复甲")
        second = make_app(code="DUP_B", name="重复乙")
        rule_a = make_rule(first, "/dup", name="重复甲")
        rule_b = make_rule(second, "/dup/x", name="重复乙")

        preview = build_preview()

        rule_a.refresh_from_db()
        rule_b.refresh_from_db()
        assert rule_a.config_status == "conflict" and rule_b.config_status == "conflict"
        marked_ids = {item["rule_id"] for item in preview["conflicts"] if item["rule_id"]}
        assert {rule_a.pk, rule_b.pk} <= marked_ids                      # 冲突清单列出两条
        assert preview["rule_count"] == 0                                # 都不参与生成
        assert preview["precheck"] == []                                 # 也不参与预检
        assert not [item for item in preview["changes"] if item["type"] == "added"]
