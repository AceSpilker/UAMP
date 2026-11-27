"""main 的单元测试：路由白名单、认证、请求体解析、统一错误响应、接口契约（第 12 节）。

把请求直接交给 ASGI 应用，不启动服务器，也不占用任何端口。
"""

from __future__ import annotations

import json
import re
import time
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import pytest
from support import (
    OLD_FRAGMENT,
    FakeNginx,
    access_log_line,
    block,
    call,
    dispatch,
    to_response,
)

from app import audit, errors, history, locking, main, publisher, security, settings
from app.fsutil import sha256_hex

if TYPE_CHECKING:  # Layout 只用于类型标注：运行期不再导入一遍 conftest
    from conftest import Layout

ROUTES = {
    ("GET", "/v1/status"),
    ("GET", "/v1/config"),
    ("POST", "/v1/validate"),
    ("POST", "/v1/publish"),
    ("POST", "/v1/rollback"),
    ("POST", "/v1/reload"),
    ("POST", "/v1/reopen-logs"),
    ("GET", "/v1/history"),
    ("GET", "/v1/error-log"),
}
HAPPY_STEPS = [("validate", True), ("backup", True), ("install", True), ("reload", True), ("verify", True)]
TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}")
ERROR_KEYS = {"code", "message", "detail"}


def body(payload: Any) -> bytes:
    """JSON 请求体；已经编码好的字节（例如空的请求体）原样返回。"""
    return payload if isinstance(payload, bytes) else json.dumps(payload).encode()


@pytest.fixture
def world(live: Path, monkeypatch: pytest.MonkeyPatch) -> SimpleNamespace:
    """外部依赖都换成替身：nginx 不真正运行，暂存校验一律通过。"""
    validated: list[str] = []
    fake = FakeNginx()
    monkeypatch.setattr(publisher, "nginx", fake)
    monkeypatch.setattr(publisher.staging, "validate", validated.append)
    return SimpleNamespace(
        fake=fake, validated=validated, content=block(access_log=access_log_line(settings.ERROR_LOG))
    )


def publish_body(world: SimpleNamespace, **overrides: Any) -> bytes:
    payload = {
        "version_no": 24,
        "content_hash": sha256_hex(world.content),
        "content": world.content,
        "operator": "uamp-server",
    }
    payload.update(overrides)
    return body({key: value for key, value in payload.items() if value is not None})


def audited(action: str) -> list[dict[str, Any]]:
    return [entry for entry in audit.read() if entry["action"] == action]


# ---------- 路由白名单 ----------


def test_exactly_the_nine_whitelisted_routes_exist() -> None:
    routes = {
        (method, str(getattr(route, "path", "")))
        for route in main.app.routes
        for method in getattr(route, "methods", None) or ()
    }
    assert routes == ROUTES


@pytest.mark.parametrize(("method", "path"), sorted(ROUTES))
def test_every_route_requires_a_signed_request(method: str, path: str) -> None:
    response = call(method, path, body(b"{}") if method == "POST" else b"", signed=False)
    assert (response.status, response.body["ok"], response.body["error"]["code"]) == (401, False, "UNAUTHORIZED")
    assert set(response.body["error"]) == ERROR_KEYS


@pytest.mark.parametrize(
    ("method", "path", "status", "code"),
    [
        ("GET", "/v1/exec", 404, "NOT_FOUND"),
        ("POST", "/v1/files", 404, "NOT_FOUND"),
        ("GET", "/docs", 404, "NOT_FOUND"),
        ("GET", "/openapi.json", 404, "NOT_FOUND"),
        ("POST", "/v1/status", 405, "METHOD_NOT_ALLOWED"),       # 没有命令或写文件接口
        ("GET", "/v1/publish", 405, "METHOD_NOT_ALLOWED"),
    ],
)
def test_there_is_no_other_interface(method: str, path: str, status: int, code: str) -> None:
    response = call(method, path, body(b"{}") if method == "POST" else b"")
    assert (response.status, response.body["ok"], response.body["error"]["code"]) == (status, False, code)


def test_the_agent_never_runs_a_shell() -> None:
    """执行层收敛：源码里调用外部程序只有 nginx -v 与 nginx -t -c 两处，都是参数列表。"""
    sources = [path.read_text(encoding="utf-8") for path in sorted(Path(main.__file__).parent.glob("*.py"))]
    for forbidden in ("shell=True", "os.system", "os.popen", "subprocess.Popen", "subprocess.call"):
        assert not any(forbidden in text for text in sources), forbidden
    assert sum(text.count("subprocess.run(") for text in sources) == 2


# ---------- 认证与防重放（PUB-018） ----------


def test_replayed_request_is_rejected_at_the_http_layer(world: SimpleNamespace) -> None:
    security.clear_nonces()
    timestamp = str(int(time.time()))
    payload = body(b"{}")
    assert call("POST", "/v1/reload", payload, nonce="a" * 32, timestamp=timestamp).status == 200
    replayed = call("POST", "/v1/reload", payload, nonce="a" * 32, timestamp=timestamp)
    assert (replayed.status, replayed.body["error"]["code"]) == (401, "REPLAYED")
    assert world.fake.reloads == 1                                  # 重放的那一次没有执行


def test_clock_skew_and_bad_token_are_unauthorized(live: Path) -> None:
    skewed = call("GET", "/v1/status", timestamp=str(int(time.time()) + 600))
    assert (skewed.status, skewed.body["error"]["code"]) == (401, "UNAUTHORIZED")
    wrong = call("GET", "/v1/status", token="wrong-token-0123456789abcdef0123456789")
    assert (wrong.status, wrong.body["error"]["code"]) == (401, "UNAUTHORIZED")


def test_rejected_requests_are_audited(live: Path) -> None:
    call("GET", "/v1/status", signed=False)
    call("GET", "/v1/status", token="wrong-token-0123456789abcdef0123456789")
    rejected = [entry for entry in audit.read() if entry["ok"] is False]
    assert len(rejected) == 2
    assert all(entry["action"] == "status" and entry["code"] == "UNAUTHORIZED" for entry in rejected)


def test_successful_reads_are_not_audited(live: Path) -> None:
    for path in ("/v1/status", "/v1/config", "/v1/history", "/v1/error-log"):
        assert call("GET", path).status == 200
    assert audit.read() == []                                       # 后台每隔几秒就查一次状态，不记


# ---------- 请求体（PUB-019） ----------


@pytest.mark.parametrize("content_type", [None, "application/json", "text/plain"])
def test_body_is_parsed_regardless_of_content_type(world: SimpleNamespace, content_type: str | None) -> None:
    response = call("POST", "/v1/reload", body(b"{}"), content_type=content_type)
    assert (response.status, response.body["data"]["reloaded"]) == (200, True)
    assert [step["step"] for step in response.body["data"]["steps"]] == ["reload", "verify"]


def test_empty_body_is_accepted_for_endpoints_without_parameters(world: SimpleNamespace) -> None:
    assert call("POST", "/v1/reopen-logs", body(b"")).body == {"ok": True, "data": {"reopened": True}}


@pytest.mark.parametrize("extra", [{"path": "/etc/passwd"}, {"cmd": "id"}, {"file": "../../etc/passwd"}])
def test_extra_fields_are_rejected_not_ignored(
    world: SimpleNamespace, live: Path, extra: dict[str, Any]
) -> None:
    response = call("POST", "/v1/publish", publish_body(world, **extra))
    assert (response.status, response.body["ok"], response.body["error"]["code"]) == (422, False, "BAD_REQUEST")
    assert world.validated == [] and world.fake.reloads == 0
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT            # 文件只写到 Agent 自己配置的路径


@pytest.mark.parametrize("payload", [{"cmd": "id"}, {"path": "/x"}, {"content": "# x"}])
def test_endpoints_without_parameters_reject_any_field(payload: dict[str, Any], world: SimpleNamespace) -> None:
    response = call("POST", "/v1/reload", body(payload))
    assert (response.status, response.body["error"]["code"]) == (422, "BAD_REQUEST")
    assert world.fake.reloads == 0


@pytest.mark.parametrize(
    ("payload", "word"),
    [
        (b"not json", "JSON"),
        (b"[1, 2]", "JSON 对象"),
        (b'{"version_no": "x", "content": "y"}', "version_no"),
        (b'{"version_no": 0, "content": "y"}', "version_no"),
        (b'{"version_no": 1}', "content"),
        (b'{"version_no": 1, "content": 5}', "content"),
        (b'{"version_no": 1, "content": "y", "content_hash": "abc"}', "content_hash"),
    ],
)
def test_malformed_bodies_are_bad_request(world: SimpleNamespace, payload: bytes, word: str) -> None:
    response = call("POST", "/v1/publish", payload)
    assert (response.status, response.body["ok"], response.body["error"]["code"]) == (422, False, "BAD_REQUEST")
    assert word in response.body["error"]["detail"]
    assert world.validated == []


def test_content_hash_must_match_the_content(world: SimpleNamespace, live: Path) -> None:
    response = call("POST", "/v1/publish", publish_body(world, content_hash="0" * 64))
    assert (response.status, response.body["error"]["code"], response.body["error"]["detail"]) == (
        422, "BAD_REQUEST", "content_hash 与 content 不符",
    )
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT


def test_oversized_body_is_too_large(world: SimpleNamespace, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "MAX_CONTENT_BYTES", 300)
    response = call("POST", "/v1/validate", body({"content": "x" * 400}))
    assert (response.status, response.body["ok"], response.body["error"]["code"]) == (413, False, "CONTENT_TOO_LARGE")


# ---------- 九个接口的响应形状（契约第 12 节） ----------


def test_status(live: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(main.nginx, "version", lambda: "1.30.8")
    response = call("GET", "/v1/status")
    assert (response.status, response.body["ok"]) == (200, True)
    data = response.body["data"]
    assert set(data) == {
        "running", "master_pid", "workers", "version", "started_at", "last_reload_at",
        "fragment", "paths", "upstream_allowlist", "upstream_domain_allowlist", "agent_version",
    }
    assert (data["running"], data["master_pid"], data["workers"]) == (False, None, None)     # 没有 pid 文件
    assert (data["started_at"], data["last_reload_at"]) == (None, None)
    assert data["version"] == "1.30.8"
    assert data["fragment"] == {
        "exists": True,
        "size": len(OLD_FRAGMENT.encode()),
        "hash": sha256_hex(OLD_FRAGMENT),
        "modified_at": data["fragment"]["modified_at"],
    }
    assert TIME.fullmatch(data["fragment"]["modified_at"])
    assert data["paths"] == {
        "nginx_bin": str(settings.NGINX_BIN),
        "nginx_etc": str(settings.NGINX_ETC),
        "fragment_path": str(settings.FRAGMENT_PATH),
        "pid_file": str(settings.PID_FILE),
        "error_log": str(settings.ERROR_LOG),
    }
    assert data["upstream_allowlist"] == ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8"]
    assert (data["upstream_domain_allowlist"], data["agent_version"]) == ([], "1.1.0")


def test_status_without_a_live_fragment(layout: Layout) -> None:
    assert call("GET", "/v1/status").body["data"]["fragment"] == {
        "exists": False, "size": None, "hash": None, "modified_at": None,
    }


def test_config(live: Path) -> None:
    data = call("GET", "/v1/config").body["data"]
    assert set(data) == {"content", "hash", "size", "modified_at"}
    assert (data["content"], data["hash"], data["size"]) == (
        OLD_FRAGMENT, sha256_hex(OLD_FRAGMENT), len(OLD_FRAGMENT.encode()),
    )
    assert TIME.fullmatch(data["modified_at"])


def test_config_without_a_live_fragment(layout: Layout) -> None:
    assert call("GET", "/v1/config").body["data"] == {
        "content": None, "hash": None, "size": None, "modified_at": None,
    }


def test_validate(world: SimpleNamespace, live: Path) -> None:
    response = call("POST", "/v1/validate", body({"content": world.content}))
    assert (response.status, response.body) == (200, {"ok": True, "data": {"valid": True, "output": ""}})
    assert world.validated == [world.content]
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT            # PUB-003：校验不触碰线上文件
    assert not history.history_dir().exists()                          # 也不新增历史
    [entry] = audited("validate")
    assert entry["ok"] is True


def test_validate_failure_is_422_with_the_emerg_line(world: SimpleNamespace, live: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    emerg = 'nginx: [emerg] unknown directive "x" in /etc/nginx/uamp/uamp.conf:3'

    def failing(fragment: str) -> None:
        raise errors.ValidationError(emerg)

    monkeypatch.setattr(publisher.staging, "validate", failing)
    response = call("POST", "/v1/validate", body({"content": world.content}))
    assert (response.status, response.body["ok"]) == (422, False)
    assert response.body["error"] == {"code": "VALIDATION_FAILED", "message": "nginx -t 未通过", "detail": emerg}
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    [entry] = audited("validate")
    assert (entry["ok"], entry["code"], entry["error"]) == (False, "VALIDATION_FAILED", emerg)


@pytest.mark.parametrize("line", ["auth_request off;", "include /etc/passwd;", "root /srv;"])
def test_unsafe_directives_are_rejected_by_the_agent_itself(
    world: SimpleNamespace, live: Path, line: str
) -> None:
    content = block(access_log=access_log_line(settings.ERROR_LOG), extra=(line,))     # PUB-007
    response = call("POST", "/v1/publish", publish_body(world, content=content, content_hash=None))
    assert (response.status, response.body["error"]["code"]) == (422, "FORBIDDEN_DIRECTIVE")
    assert line.split()[0] in response.body["error"]["detail"]
    assert world.validated == [] and world.fake.reloads == 0
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT                            # 不写入任何文件


@pytest.mark.parametrize(("target", "code"), [
    ("8.8.8.8:80", "TARGET_NOT_ALLOWED"), ("169.254.169.254:80", "TARGET_NOT_ALLOWED"),
    ("app.example.com:80", "TARGET_NOT_ALLOWED"),
])
def test_targets_outside_the_hard_boundary_are_rejected_by_the_agent_itself(
    world: SimpleNamespace, live: Path, target: str, code: str
) -> None:
    content = block(access_log=access_log_line(settings.ERROR_LOG), target=target)
    response = call("POST", "/v1/publish", publish_body(world, content=content, content_hash=None))
    assert (response.status, response.body["error"]["code"]) == (422, code)
    assert target in response.body["error"]["detail"]
    assert world.validated == [] and live.read_text(encoding="utf-8") == OLD_FRAGMENT


def test_publish(world: SimpleNamespace, live: Path) -> None:
    response = call("POST", "/v1/publish", publish_body(world))
    assert (response.status, response.body["ok"]) == (200, True)
    data = response.body["data"]
    assert set(data) == {"version_no", "content_hash", "rolled_back", "steps"}
    assert (data["version_no"], data["content_hash"], data["rolled_back"]) == (
        24, sha256_hex(world.content), False,
    )
    assert [(step["step"], step["ok"]) for step in data["steps"]] == HAPPY_STEPS
    assert all(set(step) <= {"step", "ok", "ms", "file"} for step in data["steps"])
    assert live.read_text(encoding="utf-8") == world.content
    assert world.fake.reloads == 1
    [entry] = audited("publish")
    assert (entry["ok"], entry["version_no"]) == (True, 24)


def test_rollback(world: SimpleNamespace, live: Path) -> None:
    # 设计文档里的 Django 客户端回滚时只传 content 与 version_no
    response = call("POST", "/v1/rollback", body({"version_no": 7, "content": world.content}))
    assert (response.status, response.body["ok"]) == (200, True)
    data = response.body["data"]
    assert set(data) == {"version_no", "content_hash", "rolled_back", "steps"}
    assert (data["version_no"], data["rolled_back"]) == (7, False)
    assert [(step["step"], step["ok"]) for step in data["steps"]] == HAPPY_STEPS
    assert live.read_text(encoding="utf-8") == world.content
    [entry] = audited("rollback")
    assert entry["ok"] is True


def test_failed_publish_is_audited_once_and_shows_rolled_back(world: SimpleNamespace, live: Path) -> None:
    world.fake.problems = ["nginx: [emerg] the new config is rejected"]
    response = call("POST", "/v1/publish", publish_body(world))
    assert (response.status, response.body["ok"]) == (500, False)
    assert response.body["error"] == {
        "code": "PUBLISH_FAILED_ROLLED_BACK",
        "message": "发布失败，已自动回滚",
        "detail": "nginx: [emerg] the new config is rejected",
    }
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    [entry] = audited("publish")
    assert (entry["ok"], entry["rolled_back"]) == (False, True)


def test_reload(world: SimpleNamespace) -> None:
    response = call("POST", "/v1/reload", body(b"{}"))
    assert (response.status, response.body["ok"]) == (200, True)
    data = response.body["data"]
    assert set(data) == {"reloaded", "steps"} and data["reloaded"] is True
    assert [(step["step"], step["ok"]) for step in data["steps"]] == [("reload", True), ("verify", True)]
    assert world.fake.reloads == 1


def test_reopen_logs(world: SimpleNamespace) -> None:
    response = call("POST", "/v1/reopen-logs", body(b"{}"))
    assert (response.status, response.body) == (200, {"ok": True, "data": {"reopened": True}})
    assert (world.fake.reopens, world.fake.reloads) == (1, 0)


def test_history(world: SimpleNamespace, live: Path) -> None:
    assert call("GET", "/v1/history").body == {"ok": True, "data": {"files": []}}
    call("POST", "/v1/publish", publish_body(world))
    files = call("GET", "/v1/history").body["data"]["files"]
    assert {entry["kind"] for entry in files} == {"replaced", "published"}
    for entry in files:
        assert set(entry) == {"name", "kind", "version_no", "hash", "size", "modified_at"}
    published = next(entry for entry in files if entry["kind"] == "published")
    assert (published["version_no"], published["hash"], published["size"]) == (
        24, sha256_hex(world.content), len(world.content.encode()),
    )
    replaced = next(entry for entry in files if entry["kind"] == "replaced")
    assert (replaced["version_no"], replaced["hash"]) == (None, sha256_hex(OLD_FRAGMENT))


def test_error_log(world: SimpleNamespace) -> None:
    assert call("GET", "/v1/error-log").body["data"] == {"lines": [], "truncated": False}      # 日志还没有生成
    lines = [f"2026/11/25 21:30:00 line {number}" for number in range(1, 8)]
    log = settings.ERROR_LOG
    log.parent.mkdir(parents=True, exist_ok=True)
    log.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    assert call("GET", "/v1/error-log").body["data"] == {"lines": lines, "truncated": False}   # 默认 200 行
    assert call("GET", "/v1/error-log", query="lines=2").body["data"] == {"lines": lines[-2:], "truncated": True}
    with open(log, "a", encoding="utf-8") as handle:
        handle.write("".join(f"more {number}\n" for number in range(1500)))
    data = call("GET", "/v1/error-log", query="lines=5000").body["data"]       # 上限 1000 行
    assert (len(data["lines"]), data["truncated"], data["lines"][-1]) == (1000, True, "more 1499")


@pytest.mark.parametrize("query", ["lines=abc", "lines=0", "lines=-1", "lines="])
def test_error_log_rejects_an_invalid_line_count(query: str) -> None:
    response = call("GET", "/v1/error-log", query=query)
    assert (response.status, response.body["error"]["code"]) == (422, "BAD_REQUEST")


# ---------- 错误码到 HTTP 状态的映射（契约第 12 节） ----------


@pytest.mark.parametrize(
    ("error", "status", "code"),
    [
        (errors.LockedError("busy"), 409, "LOCKED"),
        (errors.ContentTooLargeError("big"), 413, "CONTENT_TOO_LARGE"),
        (errors.BadRequest("bad"), 422, "BAD_REQUEST"),
        (errors.ContentError("FORBIDDEN_DIRECTIVE", "x"), 422, "FORBIDDEN_DIRECTIVE"),
        (errors.ContentError("TARGET_NOT_ALLOWED", "y"), 422, "TARGET_NOT_ALLOWED"),
        (errors.ValidationError("emerg"), 422, "VALIDATION_FAILED"),
        (errors.NginxError("gone"), 503, "NGINX_NOT_RUNNING"),
        (errors.PublishError("PUBLISH_FAILED_ROLLED_BACK", "rolled"), 500, "PUBLISH_FAILED_ROLLED_BACK"),
        (errors.PublishError("PUBLISH_FAILED_ROLLBACK_FAILED", "stuck"), 500, "PUBLISH_FAILED_ROLLBACK_FAILED"),
        (errors.PublishError("INSTALL_MISMATCH", "mismatch"), 500, "PUBLISH_FAILED_ROLLED_BACK"),
    ],
)
def test_error_codes_map_to_http_status(
    world: SimpleNamespace, monkeypatch: pytest.MonkeyPatch, error: Exception, status: int, code: str
) -> None:
    def failing(fragment: str) -> None:
        raise error

    monkeypatch.setattr(publisher.staging, "validate", failing)
    response = call("POST", "/v1/validate", body({"content": world.content}))
    assert (response.status, response.body["ok"], response.body["error"]["code"]) == (status, False, code)
    assert set(response.body["error"]) == ERROR_KEYS


def test_locked_while_another_publish_or_rollback_is_running(world: SimpleNamespace, live: Path) -> None:
    with locking.file_lock(settings.STATE_DIR / "publish.lock"):
        response = call("POST", "/v1/publish", publish_body(world))
        reload_response = call("POST", "/v1/reload", body(b"{}"))
    assert (response.status, response.body["error"]["code"]) == (409, "LOCKED")
    assert (reload_response.status, reload_response.body["error"]["code"]) == (409, "LOCKED")
    assert world.validated == [] and world.fake.reloads == 0
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT


def test_nginx_not_running_is_503(world: SimpleNamespace, live: Path) -> None:
    world.fake.running = False
    response = call("POST", "/v1/publish", publish_body(world))
    assert (response.status, response.body["error"]["code"], response.body["error"]["message"]) == (
        503, "NGINX_NOT_RUNNING", "找不到 master 进程",
    )
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT and world.validated == []


def test_unexpected_errors_become_internal_error_without_a_stack_trace(
    world: SimpleNamespace, monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken(fragment: str) -> None:
        raise RuntimeError("secret internal detail /etc/uamp")

    monkeypatch.setattr(publisher.staging, "validate", broken)
    sent, error = dispatch("POST", "/v1/validate", body({"content": world.content}), swallows=RuntimeError)
    assert isinstance(error, RuntimeError)
    response = to_response(sent)
    assert (response.status, response.body) == (
        500, {"ok": False, "error": {"code": "INTERNAL_ERROR", "message": "Agent 内部错误", "detail": ""}},
    )
    assert b"secret" not in response.raw                               # 堆栈只进容器日志
    [entry] = audited("validate")
    assert (entry["ok"], entry["code"], entry["error"]) == (False, "INTERNAL_ERROR", "RuntimeError")
