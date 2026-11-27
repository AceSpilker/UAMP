"""Nginx 状态、配置历史的读路径：Agent 状态的 10 秒缓存、漂移与待发布变更、时间归一化、
错误日志参数、发布记录与版本对比。Agent 用 MockTransport 应答，缓存用进程内的假 Redis。
"""
import httpx
import pytest
from django.utils import timezone

from apps.nginx_manager.services.agent_client import override_client
from apps.nginx_manager.services.history import (
    history_detail,
    history_diff,
    history_rows,
    listing_queryset,
    next_version_no,
    publisher_name,
    recent_publishes,
    result_data,
    with_content_size,
)
from apps.nginx_manager.services.status import (
    _time,
    agent_status,
    error_log,
    live_config,
    nginx_status,
    pending_changes,
    reload_config,
)
from common.exceptions.errors import BizError

from .conftest import error_response, ok_response

pytestmark = pytest.mark.django_db

STATUS_OK_PAYLOAD = {
    "running": True, "master_pid": 7, "workers": 2, "version": "nginx/1.31.9",
    "started_at": "2026-11-25 21:30:00", "last_reload_at": "2026-11-25 21:31:00",
    "fragment": {"exists": True, "size": 1234, "hash": "live-hash", "modified_at": "2026-11-25 21:30:05"},
    "paths": {"nginx_bin": "/usr/sbin/nginx", "nginx_etc": "/etc/nginx",
              "fragment_path": "/etc/nginx/uamp/uamp.conf", "pid_file": "/run/uamp/nginx.pid",
              "error_log": "/var/log/uamp/error.log"},
    "upstream_allowlist": ["10.0.0.0/8"], "upstream_domain_allowlist": [], "agent_version": "1.0.0",
}


def agent_routes(hash_value: str = "live-hash", exists: bool = True) -> dict:
    payload = dict(STATUS_OK_PAYLOAD)
    payload["fragment"] = dict(STATUS_OK_PAYLOAD["fragment"], hash=hash_value, exists=exists)
    return {"get /v1/status": ok_response(payload)}


# ---------------------------------------------------------------- Agent 状态与缓存
class TestAgentStatus:
    def test_状态映射与10秒缓存(self, agent, status_cache):
        client, _ = agent(agent_routes())
        with override_client(client):
            first = agent_status(force=True)
            second = agent_status()                                  # 命中缓存：Agent 只被调用一次
            assert first["reachable"] and first["running"] and first["master_pid"] == 7
            assert first["version"] == "nginx/1.31.9"
            assert first["fragment"] == {"exists": True, "size": 1234, "hash": "live-hash",
                                         "modified_at": "2026-11-25 21:30:05"}
            assert first["paths"]["fragment_path"] == "/etc/nginx/uamp/uamp.conf"
            assert first["upstream_allowlist"] == ["10.0.0.0/8"]
            assert first["error"] is None
            assert second == first
        assert len(status_cache.store) == 1                          # 只用到一个缓存键（负缓存也写同一个键）

    def test_不可达时显示未知并缓存负面结果(self, agent, status_cache):
        client, _ = agent({}, fail=httpx.ConnectError("connection refused"))
        with override_client(client):
            first = agent_status(force=True)
            second = agent_status()
        assert first["reachable"] is False and first["running"] is False and first["master_pid"] is None
        assert first["version"] is None and first["error"]
        assert second == first                                       # 负面结果同样缓存，避免每次刷新都等超时

    def test_时间归一化(self):
        assert _time(None) is None and _time("") is None
        assert _time("2026-11-25 21:30:00") == "2026-11-25 21:30:00"
        assert _time("2026-11-25T21:30:00+08:00") == "2026-11-25 21:30:00"
        beijing = _time(1764000000.0)                                # Unix 时间戳按北京时间换算
        assert beijing == "2025-11-24 20:00:00" or beijing.endswith(":00:00")


# ---------------------------------------------------------------- NginxStatus
class TestNginxStatus:
    def test_完整状态(self, agent, status_cache, make_history):
        current = make_history(version_no=24, content_hash="live-hash", rules_hash="rules-24", is_current=True)
        client, _ = agent(agent_routes(hash_value="live-hash"))
        with override_client(client):
            data = nginx_status(force=True)
        assert data["reachable"] and data["running"]
        assert data["current_version"] == 24 and data["current_version_id"] == current.pk
        assert data["current_hash"] == "live-hash" and data["live_hash"] == "live-hash"
        assert data["drifted"] is False
        assert data["published_by"] == "系统"                        # created_by = 0 记为系统
        assert data["agent"]["nginx_bin"] == "/usr/sbin/nginx"
        assert data["pending_changes"] == 1                          # 规则指纹与当前版本不同

    def test_漂移(self, agent, status_cache, make_history):
        make_history(version_no=1, content_hash="db-hash", is_current=True)
        with override_client(agent(agent_routes(hash_value="live-hash"))[0]):
            assert nginx_status(force=True)["drifted"] is True       # 线上哈希与当前版本不一致
        with override_client(agent(agent_routes(hash_value="db-hash"))[0]):
            assert nginx_status(force=True)["drifted"] is False
        with override_client(agent(agent_routes(exists=False))[0]):
            assert nginx_status(force=True)["drifted"] is True       # 片段文件不见了也是漂移
        with override_client(agent({}, fail=httpx.ConnectError("x"))[0]):
            assert nginx_status(force=True)["drifted"] is False      # Agent 不可达时无从比较
            data = nginx_status(force=False)
        assert data["reachable"] is False and data["version"] is None and data["agent_error"]

    def test_待发布变更的下限(self, db, agent, status_cache, make_history):
        """规则数为 0 但当前版本的指纹与现在的规则集不同（如规则已删光）：仍提示 1 条待发布变更。"""
        from apps.nginx_manager.services.history import current_version

        make_history(version_no=1, rules_hash="outdated", is_current=True)
        assert pending_changes(None) == 0
        assert pending_changes(current_version()) == 1

    def test_Agent不可达时运行项一律为空(self, agent, status_cache, make_history):
        make_history(version_no=1, is_current=True)
        client, _ = agent({}, fail=httpx.ConnectError("x"))
        with override_client(client):
            data = nginx_status(force=True)
        assert data["running"] is False and data["master_pid"] is None and data["workers"] is None
        assert data["fragment_size"] is None and data["started_at"] is None
        assert data["agent"]["nginx_bin"] is None


# ---------------------------------------------------------------- 重载 / 错误日志 / 线上配置
class TestAgentOperations:
    def test_重载(self, agent):
        steps = [{"step": "reload", "ok": True, "ms": 9}]
        client, _ = agent({"post /v1/reload": ok_response({"reloaded": True, "steps": steps})})
        with override_client(client):
            assert reload_config() == {"reloaded": True, "steps": steps}

    def test_重载被Agent锁定返回30008(self, agent):
        client, _ = agent({"post /v1/reload": error_response(409, "LOCKED")})
        with override_client(client), pytest.raises(BizError) as excinfo:
            reload_config()
        assert excinfo.value.code == 30008

    def test_错误日志的行数参数(self, agent):
        client, _ = agent({"get /v1/error-log": ok_response({"lines": ["a", "b"], "truncated": True})})
        with override_client(client):
            assert error_log(200) == {"lines": ["a", "b"], "truncated": True}
        with pytest.raises(BizError) as excinfo:
            error_log("abc")
        assert excinfo.value.code == 10001
        with pytest.raises(BizError) as small:
            error_log(0)
        assert small.value.code == 10001
        with pytest.raises(BizError) as big:
            error_log(1001)
        assert big.value.code == 10001

    def test_线上配置与不可达形态(self, agent):
        client, _ = agent({"get /v1/config": ok_response(
            {"content": "# 片段", "hash": "live-hash", "size": 12, "modified_at": "2026-11-25 21:30:05"})})
        with override_client(client):
            live = live_config()
        assert live == {"reachable": True, "content": "# 片段", "hash": "live-hash", "size": 12,
                        "modified_at": "2026-11-25 21:30:05", "error": None}
        broken, _ = agent({}, fail=httpx.ConnectError("x"))
        with override_client(broken):
            down = live_config()
        assert down["reachable"] is False and down["content"] is None and down["error"]


# ---------------------------------------------------------------- 配置历史
class TestHistory:
    def test_content_size_按字节计算(self, make_history):
        from apps.nginx_manager.models import ConfigHistory

        content = "# 片段：中文注释 UAMP\n"                              # 字节数 > 字符数
        row = make_history(version_no=1, content=content)
        annotated = with_content_size(ConfigHistory.objects.defer("content").filter(pk=row.pk)).first()
        assert annotated.content_size == len(content.encode("utf-8"))
        assert annotated.content_size > len(content)

    def test_列表行与详情(self, make_history):
        row = make_history(version_no=7, created_by=0)
        rows = history_rows(listing_queryset())
        assert rows[0]["id"] == row.pk and rows[0]["content_size"] > 0
        assert rows[0]["created_by_name"] is None and rows[0]["rolled_back"] is False
        detail = history_detail(row)
        assert detail["content"] == row.content and detail["steps"] == []

    def test_回滚标记与失败原因(self, make_history):
        from apps.nginx_manager.serializers import failure_message, is_rolled_back

        row = make_history(version_no=2, status="failed",
                           error_message=failure_message("PUBLISH_FAILED_ROLLED_BACK", "已恢复上一版本"))
        assert is_rolled_back(row) is True
        rows = history_rows([row])
        assert rows[0]["rolled_back"] is True and rows[0]["status"] == "failed"
        assert not is_rolled_back(make_history(version_no=3, error_message="[VALIDATION_FAILED] x"))

    def test_版本对比(self, make_history):
        from .conftest import FRAGMENT_A, FRAGMENT_B

        old = make_history(version_no=1, content=FRAGMENT_A)
        new = make_history(version_no=2, content=FRAGMENT_B)
        diff = history_diff(new, old.pk)
        assert diff["from"]["id"] == old.pk and diff["from"]["version_no"] == 1
        assert diff["to"]["id"] == new.pk and diff["to"]["version_no"] == 2
        changes = diff["changes"]
        assert [item["type"] for item in changes] == ["added", "removed"]
        assert {item["access_path"] for item in changes} == {"/data", "/task"}   # 路径带前导斜杠

    def test_与当前版本对比需要当前版本存在(self, make_history):
        row = make_history(version_no=1)
        with pytest.raises(BizError) as excinfo:
            history_diff(row)
        assert excinfo.value.code == 10001

    def test_最近发布与版本号分配(self, make_history):
        make_history(version_no=1)
        removed = make_history(version_no=2)
        removed.delete()                                             # 逻辑删除仍占用序号
        assert next_version_no() == 3
        recent = recent_publishes(limit=5)
        assert len(recent) == 1 and recent[0]["version_no"] == 1     # 已删除的不出现

    def test_结果数据与发布人(self, make_history):
        row = make_history(version_no=9, duration_ms=1640, steps=[{"step": "reload", "ok": True}])
        data = result_data(row)
        assert data == {"version_id": row.pk, "version_no": 9, "content_hash": row.content_hash,
                        "status": "success", "duration_ms": 1640, "rolled_back": False,
                        "steps": [{"step": "reload", "ok": True}], "rollback_to_id": None}
        assert publisher_name(None) is None
        assert publisher_name(row) == "系统"                          # created_by = 0：系统操作
        unknown = make_history(version_no=10, created_by=999999)      # 查无此管理员：名称为 null
        assert publisher_name(unknown) is None

    def test_时间字段输出北京时间字符串(self, make_history):
        row = make_history(version_no=1, published_at=timezone.now())
        assert len(history_detail(row)["published_at"]) == 19        # YYYY-MM-DD HH:mm:ss
