"""Agent 客户端：请求签名、响应信封的解析与错误翻译（全部用 MockTransport 在内存里应答）。"""
import hashlib
import hmac
import json

import httpx
import pytest

from apps.nginx_manager.exceptions import CONTENT_ERROR_CODES, ROLLED_BACK, AgentError
from apps.nginx_manager.services.agent_client import (
    AgentClient,
    agent_steps,
    content_hash,
    get_client,
    override_client,
    signing_headers,
    translate,
)
from common.exceptions.errors import AGENT_UNAVAILABLE, BizError

from .conftest import error_response, make_agent, ok_response

TOKEN = "uamp-test-token"


# ---------------------------------------------------------------- 签名
class TestSigningHeaders:
    def test_签名按约定计算(self):
        body = b'{"content": "x"}'
        headers = signing_headers(TOKEN, body, timestamp=1_700_000_000, nonce="ab" * 16)
        assert set(headers) == {"X-Agent-Token", "X-Agent-Timestamp", "X-Agent-Nonce", "X-Agent-Signature"}
        assert headers["X-Agent-Timestamp"] == "1700000000" and headers["X-Agent-Nonce"] == "ab" * 16
        message = b"\n".join([b"1700000000", ("ab" * 16).encode(), hashlib.sha256(body).hexdigest().encode()])
        expected = hmac.new(TOKEN.encode(), message, hashlib.sha256).hexdigest()
        assert headers["X-Agent-Signature"] == expected and len(expected) == 64

    def test_默认时间戳与随机数(self):
        headers = signing_headers(TOKEN, b"")
        assert int(headers["X-Agent-Timestamp"]) > 0
        assert len(headers["X-Agent-Nonce"]) == 32                   # 16 字节随机数的十六进制

    def test_内容哈希(self):
        assert content_hash("片段") == hashlib.sha256("片段".encode()).hexdigest()


# ---------------------------------------------------------------- 响应信封
class TestCall:
    def test_成功信封返回data(self):
        client, _ = make_agent({"get /v1/status": ok_response({"running": True, "workers": 2})})
        assert client.status() == {"running": True, "workers": 2}

    def test_发布请求体的形状与签名头(self):
        seen = {}

        def handler(request: httpx.Request) -> httpx.Response:
            seen["body"] = json.loads(request.read())
            seen["headers"] = dict(request.headers)
            return ok_response({"version_no": 1, "content_hash": "x", "rolled_back": False, "steps": []})

        client = AgentClient(transport=httpx.MockTransport(handler))
        client.publish("# 片段", 1, operator="ops")
        assert seen["body"] == {
            "content": "# 片段", "version_no": 1, "content_hash": content_hash("# 片段"), "operator": "ops",
        }
        assert seen["headers"]["x-agent-signature"]                  # 请求都带四个签名头
        assert len(seen["headers"]["x-agent-signature"]) == 64

    def test_失败信封抛AgentError并保留明细与分步(self):
        steps = [{"step": "reload", "ok": False}]
        client, _ = make_agent({"post /v1/publish": error_response(500, "PUBLISH_FAILED_ROLLED_BACK",
                                                                   detail="emerg", steps=steps)})
        with pytest.raises(AgentError) as excinfo:
            client.publish("# 片段", 1)
        assert excinfo.value.code == ROLLED_BACK and excinfo.value.detail == "emerg"
        assert excinfo.value.status == 500 and excinfo.value.steps == steps

    def test_非JSON响应按不可用处理(self):
        client = AgentClient(transport=httpx.MockTransport(lambda request: httpx.Response(502, text="Bad Gateway")))
        with pytest.raises(BizError) as excinfo:
            client.status()
        assert excinfo.value.code == AGENT_UNAVAILABLE

    def test_没有ok键的响应按不可用处理(self):
        client = AgentClient(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={"data": 1})))
        with pytest.raises(BizError) as excinfo:
            client.status()
        assert excinfo.value.code == AGENT_UNAVAILABLE

    def test_传输错误按不可用处理(self):
        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("connection refused")

        client = AgentClient(transport=httpx.MockTransport(handler))
        with pytest.raises(BizError) as excinfo:
            client.status()
        assert excinfo.value.code == AGENT_UNAVAILABLE and "ConnectError" in excinfo.value.data["detail"]

    def test_错误日志行数收窄到上限(self):
        paths = []

        def handler(request: httpx.Request) -> httpx.Response:
            paths.append(request.url.query.decode())
            return ok_response({"lines": [], "truncated": False})

        client = AgentClient(transport=httpx.MockTransport(handler))
        client.error_log(5000)
        client.error_log(0)
        client.error_log(200)
        assert paths == ["lines=1000", "lines=1", "lines=200"]


# ---------------------------------------------------------------- 替换客户端的缝隙
def test_上下文内替换退出后恢复():
    fake, _ = make_agent({})
    with override_client(fake):
        assert get_client() is fake
    assert get_client() is not fake


# ---------------------------------------------------------------- 错误翻译
class TestTranslateAndSteps:
    def test_推断的分步结果(self):
        steps = agent_steps(AgentError(ROLLED_BACK, detail="emerg"))
        assert [item["step"] for item in steps] == ["validate", "backup", "install", "reload", "rollback"]
        assert all(item.get("inferred") for item in steps) and steps[-1]["ok"] is True
        failed = agent_steps(AgentError("PUBLISH_FAILED_ROLLBACK_FAILED", detail="emerg"))
        assert failed[-1]["ok"] is False
        given = [{"step": "reload", "ok": False}]
        assert agent_steps(AgentError("INTERNAL_ERROR", steps=given)) == given   # Agent 带了 steps 就用它

    def test_各类错误的平台错误码(self):
        cases = [
            (AgentError("VALIDATION_FAILED", detail="nginx: [emerg] ..."), 30007),
            (AgentError("FORBIDDEN_DIRECTIVE"), 30006),
            (AgentError("TARGET_NOT_ALLOWED"), 30006),
            (AgentError("CONTENT_TOO_LARGE"), 30006),
            (AgentError("LOCKED"), 30008),
            (AgentError(ROLLED_BACK), 30011),
            (AgentError("PUBLISH_FAILED_ROLLBACK_FAILED"), 30012),
            (AgentError("NGINX_NOT_RUNNING"), 30010),
            (AgentError("UNAUTHORIZED"), 30010),
            (AgentError("REPLAYED"), 30010),
            (AgentError("SOMETHING_NEW"), 30010),
        ]
        for error, expected in cases:
            assert translate(error).code == expected, error.code
        syntax = translate(AgentError("VALIDATION_FAILED", detail="nginx: [emerg] x:12"))
        assert syntax.data["output"] == "nginx: [emerg] x:12"
        rolled_back = translate(AgentError(ROLLED_BACK, detail="emerg", steps=[{"step": "reload", "ok": False}]))
        assert rolled_back.data["steps"] == [{"step": "reload", "ok": False}]

    def test_内容类错误码集合(self):
        assert {"VALIDATION_FAILED", "FORBIDDEN_DIRECTIVE", "TARGET_NOT_ALLOWED", "CONTENT_TOO_LARGE"} == set(
            CONTENT_ERROR_CODES)
        assert AgentError("VALIDATION_FAILED").is_content_error
        assert not AgentError("LOCKED").is_content_error

    def test_从响应构造AgentError(self):
        error = AgentError.from_response(
            {"ok": False, "error": {"code": "LOCKED", "message": "已有发布在执行", "detail": "lock"}},
            status=409,
        )
        assert error.code == "LOCKED" and error.status == 409 and error.detail == "lock"
        fallback = AgentError.from_response({"ok": False}, status=500)   # 没有 error 结构时兜底
        assert fallback.code == "INTERNAL_ERROR"
