"""发布与回滚的编排：用假 Agent（MockTransport）覆盖成功与各类失败，核对错误码、发布记录与规则状态。

入口探测与发布锁已由 tests/conftest.py 关掉（没有 Nginx、不连 Redis）；"已有发布进行中"用 busy_lock 夹具。
"""
import httpx
import pytest

from apps.nginx_manager.models import STATUS_ROLLED_BACK, ConfigHistory
from apps.nginx_manager.services.agent_client import content_hash
from apps.nginx_manager.services.history import is_rolled_back, next_version_no
from apps.nginx_manager.services.publish import publish_config, rollback_config, validate_config
from apps.proxy.models import ProxyRule
from apps.proxy.services import rules_hash
from common.exceptions.errors import BizError

from .conftest import AGENT_STEPS, FRAGMENT_A, FRAGMENT_B, error_response, ok_response

pytestmark = pytest.mark.django_db

PUBLISH_OK = {"post /v1/publish": ok_response({
    "version_no": 1, "content_hash": "?", "rolled_back": False, "steps": AGENT_STEPS,
})}
ROLLBACK_OK = {"post /v1/rollback": ok_response({
    "version_no": 3, "content_hash": "?", "rolled_back": False, "steps": AGENT_STEPS,
})}


def failed_history() -> ConfigHistory:
    return ConfigHistory.objects.get()


# ---------------------------------------------------------------- 发布成功
class TestPublishSuccess:
    def test_成功发布写出当前版本并把规则置为已发布(self, db, agent, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data")
        client, calls = agent(PUBLISH_OK)
        result = publish_config(rules_hash(), client=client)

        assert set(result) == {"version_id", "version_no", "content_hash", "status", "duration_ms", "rolled_back",
                               "steps", "rollback_to_id"}
        assert result["status"] == "success" and result["version_no"] == 1 and result["steps"] == AGENT_STEPS
        assert result["rolled_back"] is False and result["rollback_to_id"] is None

        row = ConfigHistory.objects.get()
        assert row.is_current and row.status == "success" and row.trigger_type == "manual"
        assert row.steps == AGENT_STEPS and row.published_at is not None
        assert row.duration_ms is not None and row.content_hash == content_hash(row.content)

        assert [(method, path) for method, path, _payload in calls] == [("POST", "/v1/publish")]
        assert calls[0][2]["version_no"] == 1
        assert calls[0][2]["content"] == row.content
        assert calls[0][2]["content_hash"] == content_hash(row.content)
        assert calls[0][2]["operator"] == "uamp-server"               # 没有请求上下文（测试直调服务）

        rule.refresh_from_db()
        assert rule.config_status == "published"

    def test_无规则的片段同样可以发布(self, db, agent):
        """PUB-017：全部停用后片段只剩注释头，发布成功。"""
        client, _calls = agent(PUBLISH_OK)
        result = publish_config(rules_hash(), client=client)
        assert result["status"] == "success"
        assert "location" not in ConfigHistory.objects.get().content


# ---------------------------------------------------------------- 发布前的拦截
class TestPublishGuards:
    def test_规则在预览之后被修改返回30009(self, db, agent):
        client, calls = agent()
        with pytest.raises(BizError) as excinfo:
            publish_config("mismatch", client=client)
        assert excinfo.value.code == 30009
        assert calls == [] and ConfigHistory.objects.count() == 0

    def test_存在冲突返回30003(self, db, agent, make_app, make_rule):
        app = make_app()
        make_rule(app, "/data")
        make_rule(app, "/data/sub")                                   # 互为前缀：历史数据场景
        client, calls = agent()
        with pytest.raises(BizError) as excinfo:
            publish_config(rules_hash(), client=client)
        assert excinfo.value.code == 30003
        assert excinfo.value.data["conflicts"]
        assert calls == [] and ConfigHistory.objects.count() == 0

    def test_内容没有通过自检返回30006且不调用Agent(self, db, agent, make_app, make_rule):
        app = make_app()
        rule = make_rule(app, "/data")
        # 绕过保存校验直接改库：模拟"白名单收紧后仍有旧规则"或字段被篡改
        ProxyRule.objects.filter(pk=rule.pk).update(
            extra_headers=[{"name": "X-Note", "value": "auth_request off"}],
        )
        client, calls = agent()
        with pytest.raises(BizError) as excinfo:
            publish_config(rules_hash(), client=client)
        assert excinfo.value.code == 30006
        assert calls == [] and ConfigHistory.objects.count() == 0

    def test_Redis锁被占用返回30008(self, db, agent, busy_lock, make_app, make_rule):
        app = make_app()
        make_rule(app, "/data")
        client, calls = agent(PUBLISH_OK)
        with pytest.raises(BizError) as excinfo:
            publish_config(rules_hash(), client=client)
        assert excinfo.value.code == 30008
        assert calls == [] and ConfigHistory.objects.count() == 0


# ---------------------------------------------------------------- 发布失败（Agent 一侧）
class TestPublishFailures:
    def test_语法校验失败返回30007并留下记录(self, db, agent, make_app, make_rule):
        detail = 'nginx: [emerg] unknown directive "foo" in /etc/nginx/uamp/uamp.conf:12'
        client, _ = agent({"post /v1/publish": error_response(422, "VALIDATION_FAILED", detail=detail)})
        make_rule(make_app(), "/data")
        with pytest.raises(BizError) as excinfo:
            publish_config(rules_hash(), client=client)
        assert excinfo.value.code == 30007
        assert "[emerg]" in excinfo.value.data["output"]

        row = failed_history()
        assert row.status == "failed" and row.is_current is False and row.version_no == 1
        assert row.validation_output == detail and row.error_message.startswith("[VALIDATION_FAILED]")
        assert next_version_no() == 2                                 # 失败的尝试同样占用序号

    def test_内容被Agent拒绝返回30006(self, db, agent, make_app, make_rule):
        client, _ = agent({"post /v1/publish": error_response(422, "FORBIDDEN_DIRECTIVE", detail="include")})
        make_rule(make_app(), "/data")
        with pytest.raises(BizError) as excinfo:
            publish_config(rules_hash(), client=client)
        assert excinfo.value.code == 30006
        row = failed_history()
        assert row.error_message.startswith("[FORBIDDEN_DIRECTIVE]") and row.validation_output is None

    def test_Agent不可达返回30010(self, db, agent, make_app, make_rule):
        client, _ = agent({}, fail=httpx.ConnectError("connection refused"))
        make_rule(make_app(), "/data")
        with pytest.raises(BizError) as excinfo:
            publish_config(rules_hash(), client=client)
        assert excinfo.value.code == 30010
        row = failed_history()
        assert row.error_message.startswith("[AGENT_UNREACHABLE]") and row.steps == []

    def test_Agent被锁定返回30008且不留记录(self, db, agent, make_app, make_rule):
        client, _ = agent({"post /v1/publish": error_response(409, "LOCKED")})
        make_rule(make_app(), "/data")
        with pytest.raises(BizError) as excinfo:
            publish_config(rules_hash(), client=client)
        assert excinfo.value.code == 30008
        assert ConfigHistory.objects.count() == 0                     # 被拒之门外不算一次尝试

    def test_重载失败已自动回滚返回30011(self, db, agent, make_app, make_rule):
        client, _ = agent({"post /v1/publish": error_response(500, "PUBLISH_FAILED_ROLLED_BACK",
                                                              detail="nginx: [emerg] reload failed",
                                                              steps=AGENT_STEPS)})
        rule = make_rule(make_app(), "/data")
        with pytest.raises(BizError) as excinfo:
            publish_config(rules_hash(), client=client)
        assert excinfo.value.code == 30011
        assert "reload failed" in excinfo.value.data["detail"]
        assert excinfo.value.data["steps"] == AGENT_STEPS

        row = failed_history()
        assert row.error_message.startswith("[PUBLISH_FAILED_ROLLED_BACK]")
        assert is_rolled_back(row) is True and row.steps == AGENT_STEPS
        rule.refresh_from_db()
        assert rule.config_status == "pending"                        # 没有发布成功：规则回到待发布
        assert ConfigHistory.objects.filter(is_current=True).count() == 0

    def test_回滚也失败返回30012(self, db, agent, make_app, make_rule):
        client, _ = agent({"post /v1/publish": error_response(500, "PUBLISH_FAILED_ROLLBACK_FAILED",
                                                              detail="reload failed again", steps=AGENT_STEPS)})
        make_rule(make_app(), "/data")
        with pytest.raises(BizError) as excinfo:
            publish_config(rules_hash(), client=client)
        assert excinfo.value.code == 30012
        assert ConfigHistory.objects.get().error_message.startswith("[PUBLISH_FAILED_ROLLBACK_FAILED]")


# ---------------------------------------------------------------- 回滚
class TestRollback:
    def test_回滚成功写出回滚记录并替换当前版本(self, db, agent, make_history):
        v1 = make_history(version_no=1, content=FRAGMENT_A)
        v2 = make_history(version_no=2, content=FRAGMENT_B, is_current=True)
        client, calls = agent(ROLLBACK_OK)

        result = rollback_config(v1.pk, client=client)
        assert result["status"] == "success" and result["version_no"] == 3
        assert result["rollback_to_id"] == v1.pk

        new = ConfigHistory.objects.get(version_no=3)
        assert new.trigger_type == "rollback" and new.is_current and new.rollback_to_id == v1.pk
        assert new.content == FRAGMENT_A and new.content_hash == content_hash(FRAGMENT_A)
        v2.refresh_from_db()
        assert v2.is_current is False and v2.status == STATUS_ROLLED_BACK    # 被明确否定，不再出现在可回滚列表
        v1.refresh_from_db()
        assert v1.status == "success" and v1.is_current is False
        assert calls[0][2]["version_no"] == 3 and calls[0][2]["content"] == FRAGMENT_A

    def test_只能回滚到成功且非当前的版本(self, db, agent, make_history):
        client, _calls = agent(ROLLBACK_OK)
        v1 = make_history(version_no=1, content=FRAGMENT_A)
        current = make_history(version_no=2, content=FRAGMENT_B, is_current=True)
        failed = make_history(version_no=3, status="failed")
        replaced = make_history(version_no=4, status=STATUS_ROLLED_BACK)

        with pytest.raises(BizError) as current_error:
            rollback_config(current.pk, client=client)
        assert current_error.value.code == 10003
        with pytest.raises(BizError) as failed_error:
            rollback_config(failed.pk, client=client)
        assert failed_error.value.code == 10003
        with pytest.raises(BizError) as replaced_error:
            rollback_config(replaced.pk, client=client)
        assert replaced_error.value.code == 10003

        result = rollback_config(v1.pk, client=client)
        assert result["rollback_to_id"] == v1.pk

    def test_版本不存在返回10002(self, db, agent):
        client, _ = agent()
        with pytest.raises(BizError) as excinfo:
            rollback_config(999999, client=client)
        assert excinfo.value.code == 10002

    def test_目标内容没有通过当前安全校验返回30006(self, db, agent, make_history):
        unsafe = FRAGMENT_A.replace("rewrite ^/data/(.*)$ /$1 break;", "include /etc/passwd;")
        v1 = make_history(version_no=1, content=unsafe)
        make_history(version_no=2, content=FRAGMENT_B, is_current=True)
        client, calls = agent()
        with pytest.raises(BizError) as excinfo:
            rollback_config(v1.pk, client=client)
        assert excinfo.value.code == 30006
        assert calls == [] and ConfigHistory.objects.count() == 2     # 校验阶段的失败不留记录


# ---------------------------------------------------------------- 校验
class TestValidate:
    def test_校验通过(self, db, agent):
        client, calls = agent({"post /v1/validate": ok_response({"valid": True, "output": ""})})
        assert validate_config(rules_hash(), client=client) == {"valid": True, "output": ""}
        assert [(method, path) for method, path, _payload in calls] == [("POST", "/v1/validate")]

    def test_规则已变更返回30009(self, db, agent):
        client, calls = agent()
        with pytest.raises(BizError) as excinfo:
            validate_config("mismatch", client=client)
        assert excinfo.value.code == 30009 and calls == []

    def test_Agent语法校验失败返回30007(self, db, agent):
        detail = "nginx: [emerg] unexpected ;"
        client, _ = agent({"post /v1/validate": error_response(422, "VALIDATION_FAILED", detail=detail)})
        with pytest.raises(BizError) as excinfo:
            validate_config(rules_hash(), client=client)
        assert excinfo.value.code == 30007 and excinfo.value.data["output"] == detail

    def test_Agent报告校验不通过同样返回30007(self, db, agent):
        """Agent 以 ok=true 报 valid=false 的情况也要当成失败（30007），不能把失败当成功返回。"""
        routes = {"post /v1/validate": ok_response({"valid": False, "output": "nginx: [emerg] x"})}
        client, _ = agent(routes)
        with pytest.raises(BizError) as excinfo:
            validate_config(rules_hash(), client=client)
        assert excinfo.value.code == 30007 and excinfo.value.data["output"] == "nginx: [emerg] x"
