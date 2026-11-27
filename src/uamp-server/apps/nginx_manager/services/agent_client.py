"""Nginx Agent 客户端：Unix socket + 令牌签名，九个白名单操作。

签名把时间戳、随机数与请求体摘要绑在一起：抓到一次请求也无法改写请求体或重复使用。
客户端只做两件事：发请求、认响应。
- 连不上 Agent、响应不是约定的结构 → BizError(30010)；
- Agent 报出的业务错误 → AgentError，由 translate() 翻译成平台错误码。发布 / 回滚失败时还要据此写发布记录，
  所以翻译放在调用方，而不是在客户端里直接抛 BizError。
Django 后端不需要、也永远不获得执行 Shell 命令或写任意文件的能力：请求体里只有配置内容与版本号。
"""
from __future__ import annotations

import hashlib
import hmac
import json
import logging
import secrets
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
from django.conf import settings

# 平台错误码。30012 的常量与 Agent 的错误码同名，这里换个名字，免得和下面 Agent 的字符串混用
from common.exceptions.errors import (
    AGENT_UNAVAILABLE,
    CONFIG_UNSAFE,
    NGINX_SYNTAX,
    PUBLISH_BUSY,
    PUBLISH_FAILED_ROLLED_BACK,
    BizError,
)
from common.exceptions.errors import ROLLBACK_FAILED as ROLLBACK_FAILED_CODE
from common.logging import log_event

from ..exceptions import ROLLBACK_FAILED, ROLLED_BACK, AgentError

logger = logging.getLogger("uamp.nginx")

# 没有配置 AGENT_BASE_URL 时一律走 Unix socket；URL 里仍然要有一个主机名，这里随便给一个
PLACEHOLDER_BASE = "http://agent"


def content_hash(content: str) -> str:
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def signing_headers(token: str, body: bytes, *, timestamp: int | None = None, nonce: str | None = None) -> dict:
    """每个请求都带的四个头。签名 = HMAC-SHA256(令牌, 时间戳 + 换行 + 随机数 + 换行 + 请求体 SHA-256)。"""
    stamp = str(int(time.time()) if timestamp is None else int(timestamp))
    nonce = nonce or secrets.token_hex(16)                 # 16 字节随机数的十六进制
    message = b"\n".join([stamp.encode(), nonce.encode(), hashlib.sha256(body).hexdigest().encode()])
    return {
        "X-Agent-Token": token,
        "X-Agent-Timestamp": stamp,
        "X-Agent-Nonce": nonce,
        "X-Agent-Signature": hmac.new(token.encode(), message, hashlib.sha256).hexdigest(),
    }


def _envelope(response: httpx.Response) -> dict:
    """响应体必须是 {ok, data} 或 {ok: false, error}；别的一律当作 Agent 不可用。"""
    try:
        data = response.json()
    except ValueError:
        data = None
    if not isinstance(data, dict) or "ok" not in data:
        raise BizError(AGENT_UNAVAILABLE, detail=f"Agent 返回了无法识别的响应（HTTP {response.status_code}）") from None
    return data


class AgentClient:
    def __init__(self, transport: httpx.BaseTransport | None = None):
        # 开发环境可以用 AGENT_BASE_URL 经 TCP 调用本机的 Agent；其余情况只连 Unix socket
        base = (getattr(settings, "AGENT_BASE_URL", "") or "").strip().rstrip("/")
        self.base_url = base or PLACEHOLDER_BASE
        self.uds = None if base else settings.AGENT_SOCKET
        if transport is None:
            transport = httpx.HTTPTransport() if base else httpx.HTTPTransport(uds=self.uds)
        # 只连 Agent：连接 3 秒，整体 60 秒（发布含验证最多需要十几秒）。不走环境变量里的代理。
        self._http = httpx.Client(
            transport=transport,
            base_url=self.base_url,
            trust_env=False,
            timeout=httpx.Timeout(settings.AGENT_TIMEOUT_SECONDS, connect=settings.AGENT_CONNECT_TIMEOUT_SECONDS),
        )

    def close(self) -> None:
        self._http.close()

    def _call(self, method: str, path: str, payload: dict | None = None) -> dict:
        body = json.dumps(payload).encode() if payload is not None else b""
        headers = signing_headers(settings.AGENT_TOKEN, body)
        try:
            response = self._http.request(method, path, content=body, headers=headers)
        except httpx.TransportError as exc:                 # 连接不上 socket、超时
            raise BizError(AGENT_UNAVAILABLE, detail=f"Agent 不可达（{type(exc).__name__}）") from exc
        data = _envelope(response)
        if not data.get("ok"):
            raise AgentError.from_response(data, response.status_code)
        result = data.get("data")
        return result if isinstance(result, dict) else {}

    # ---- 九个白名单操作（请求体与返回结构见契约第 12 节）----
    def status(self) -> dict:
        return self._call("GET", "/v1/status")

    def current_config(self) -> dict:
        return self._call("GET", "/v1/config")

    def validate(self, content: str) -> dict:
        return self._call("POST", "/v1/validate", {"content": content})

    def publish(self, content: str, version_no: int, operator: str = "uamp-server") -> dict:
        return self._call("POST", "/v1/publish", {
            "content": content, "version_no": version_no, "content_hash": content_hash(content), "operator": operator,
        })

    def rollback(self, content: str, version_no: int, operator: str = "uamp-server") -> dict:
        return self._call("POST", "/v1/rollback", {
            "content": content, "version_no": version_no, "content_hash": content_hash(content), "operator": operator,
        })

    def reload(self) -> dict:
        return self._call("POST", "/v1/reload", {})

    def reopen_logs(self) -> dict:
        return self._call("POST", "/v1/reopen-logs", {})

    def history(self) -> dict:
        return self._call("GET", "/v1/history")

    def error_log(self, lines: int = 200) -> dict:
        return self._call("GET", f"/v1/error-log?lines={max(1, min(int(lines), 1000))}")


_client: AgentClient | None = None
_signature: tuple | None = None
_override: AgentClient | None = None


def get_client() -> AgentClient:
    """进程内复用的客户端。连接参数（基础地址、socket 路径）变化后重建，测试里用 override_settings 换地址同样生效。"""
    if _override is not None:
        return _override
    global _client, _signature
    signature = (
        (getattr(settings, "AGENT_BASE_URL", "") or "").strip().rstrip("/"),
        settings.AGENT_SOCKET,
        settings.AGENT_TIMEOUT_SECONDS,
        settings.AGENT_CONNECT_TIMEOUT_SECONDS,
    )
    if _client is None or _signature != signature:
        if _client is not None:
            _client.close()
        _client, _signature = AgentClient(), signature
    return _client


def reset_client() -> None:
    global _client, _signature
    if _client is not None:
        _client.close()
    _client, _signature = None, None


@contextmanager
def override_client(client: AgentClient | None) -> Iterator[AgentClient | None]:
    """临时替换进程内的客户端，退出时恢复。

    测试用它注入带 MockTransport 的假 Agent，本地联调用它指向别的地址；
    业务代码不调用它，一律经 get_client() 取客户端。
    """
    global _override
    previous, _override = _override, client
    try:
        yield client
    finally:
        _override = previous


def agent_steps(exc: AgentError) -> list[dict]:
    """分步结果。Agent 在错误里带了 steps 就用它；没带时按它的发布流程还原。

    这两个错误只会在"重载后验证"这一步出现，前面的暂存校验、备份、替换、重载必然已经执行；
    还原出来的步骤带 inferred = true，与 Agent 实际返回的区分开。
    """
    if exc.steps:
        return exc.steps
    ok = exc.code == ROLLED_BACK
    return [
        {"step": "validate", "ok": True, "inferred": True},
        {"step": "backup", "ok": True, "inferred": True},
        {"step": "install", "ok": True, "inferred": True},
        {"step": "reload", "ok": False, "error": exc.detail, "inferred": True},
        {"step": "rollback", "ok": ok, "error": None if ok else exc.detail, "inferred": True},
    ]


def translate(exc: AgentError) -> BizError:
    """Agent 错误码 → 平台错误码。

    VALIDATION_FAILED → 30007（data.output 为带文件与行号的 emerg 行）
    FORBIDDEN_DIRECTIVE / TARGET_NOT_ALLOWED / CONTENT_TOO_LARGE → 30006
    LOCKED → 30008；PUBLISH_FAILED_ROLLED_BACK → 30011；PUBLISH_FAILED_ROLLBACK_FAILED → 30012
    其余（NGINX_NOT_RUNNING、UNAUTHORIZED / REPLAYED、INTERNAL_ERROR、未知错误码）→ 30010
    """
    code = exc.code
    detail = exc.detail or exc.message or "Agent 未说明原因"
    if code == "VALIDATION_FAILED":
        return BizError(NGINX_SYNTAX, data={"output": detail, "detail": detail})
    if code in ("FORBIDDEN_DIRECTIVE", "TARGET_NOT_ALLOWED", "CONTENT_TOO_LARGE"):
        return BizError(CONFIG_UNSAFE, detail=detail)
    if code == "LOCKED":
        return BizError(PUBLISH_BUSY, detail="Agent 正在执行另一个发布或回滚，请稍后重试")
    if code == ROLLED_BACK:
        return BizError(PUBLISH_FAILED_ROLLED_BACK, data={"detail": detail, "steps": agent_steps(exc)})
    if code == ROLLBACK_FAILED:
        return BizError(ROLLBACK_FAILED_CODE, data={"detail": detail, "steps": agent_steps(exc)})
    if code == "NGINX_NOT_RUNNING":
        return BizError(
            AGENT_UNAVAILABLE,
            detail=f"Nginx 没有在运行（找不到 master 进程），请检查 Nginx 服务：{detail}",
        )
    if code in ("UNAUTHORIZED", "REPLAYED"):
        return BizError(
            AGENT_UNAVAILABLE,
            detail=f"Agent 拒绝了请求（{code}）：请检查 Agent 的令牌配置与两边的系统时间",
        )
    return BizError(AGENT_UNAVAILABLE, detail=f"Agent 不可用（{code}）：{detail}")


@contextmanager
def agent_errors(*, action: str) -> Iterator[None]:
    """把 AgentError 翻译成平台错误码并记一条告警日志。发布 / 回滚要自己接住 AgentError 写发布记录，不走这里。"""
    try:
        yield
    except AgentError as exc:
        log_event(logger, logging.WARNING, f"Agent {action} 失败", agent_code=exc.code, detail=exc.detail,
                  http_status=exc.status)
        raise translate(exc) from exc


__all__ = [
    "AgentClient",
    "agent_errors",
    "agent_steps",
    "content_hash",
    "get_client",
    "override_client",
    "reset_client",
    "signing_headers",
    "translate",
]
