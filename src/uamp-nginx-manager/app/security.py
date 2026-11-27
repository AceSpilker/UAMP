"""请求认证与防重放：令牌、签名、时间戳与防重放、请求体大小限制。

每个请求都必须带四个请求头：
    X-Agent-Token       共享令牌
    X-Agent-Timestamp   Unix 秒级时间戳，与 Agent 时钟相差超过 60 秒即拒绝
    X-Agent-Nonce       16 字节随机数的十六进制，5 分钟内不可重复
    X-Agent-Signature   HMAC-SHA256(令牌, 时间戳 + 换行 + 随机数 + 换行 + 请求体 SHA-256) 的十六进制
签名把时间戳、随机数与请求体摘要绑在一起：抓到一次请求也无法改写请求体或重复使用。
这是所有路由共用的依赖，先于请求体解析执行，未通过认证的请求到不了任何接口。
"""

import hashlib
import hmac
import re
import time
from collections import OrderedDict
from typing import Any

from fastapi import Header, Request

from . import audit, settings
from .errors import AuthError, ContentTooLargeError

MAX_SKEW, NONCE_TTL = 60, 300
_NONCE_RE = re.compile(r"[0-9a-f]{32}")
_TIMESTAMP_RE = re.compile(r"[0-9]{1,13}")
_seen: OrderedDict[str, float] = OrderedDict()       # Agent 为单实例，进程内去重即可


def signature(token: str, timestamp: str, nonce: str, body: bytes) -> str:
    """与 Django 侧 AgentClient 完全相同的签名算法。"""
    message = b"\n".join(
        [timestamp.encode(), nonce.encode(), hashlib.sha256(body).hexdigest().encode()]
    )
    return hmac.new(token.encode(), message, hashlib.sha256).hexdigest()


def clear_nonces() -> None:
    _seen.clear()


def _monotonic() -> float:
    return time.monotonic()


def _equal(received: str, expected: str) -> bool:
    """恒定时间比较。请求头里可能出现非 ASCII 字符，按 UTF-8 字节比较，避免 compare_digest 对字符串抛 TypeError。"""
    try:
        return hmac.compare_digest(received.encode("utf-8"), expected.encode("utf-8"))
    except UnicodeEncodeError:
        return False


def _declared_too_large(request: Request) -> bool:
    declared = request.headers.get("content-length")
    if declared is None:
        return False
    # 声明值读不出来也按超限处理：无法证明它在上限之内
    return not (declared.isascii() and declared.isdigit()) or int(declared) > settings.MAX_CONTENT_BYTES


async def _read_body(request: Request) -> bytes:
    """不信任 Content-Length（分块传输时根本没有它）：按流读取，累计超过上限立即停止，不把超大请求体整个读进内存。"""
    limit = settings.MAX_CONTENT_BYTES
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > limit:
            raise ContentTooLargeError(f"请求体超过 {limit} 字节")
        chunks.append(chunk)
    return b"".join(chunks)


async def verified(
    request: Request,
    x_agent_token: str | None = Header(None),
    x_agent_timestamp: str | None = Header(None),
    x_agent_nonce: str | None = Header(None),
    x_agent_signature: str | None = Header(None),
) -> None:
    audit.begin(request.scope.get("uamp_peer"))
    if _declared_too_large(request):
        raise ContentTooLargeError(f"请求体超过 {settings.MAX_CONTENT_BYTES} 字节")
    token = settings.AGENT_TOKEN
    if not x_agent_token or not _equal(x_agent_token, token):
        raise AuthError("UNAUTHORIZED", "令牌不一致")
    if not x_agent_timestamp or not x_agent_nonce or not x_agent_signature:
        raise AuthError("UNAUTHORIZED", "缺少认证请求头")
    if not _TIMESTAMP_RE.fullmatch(x_agent_timestamp):
        raise AuthError("UNAUTHORIZED", "时间戳格式错误")
    if abs(time.time() - int(x_agent_timestamp)) > MAX_SKEW:          # 超出时间窗口
        raise AuthError("UNAUTHORIZED", f"时间戳与 Agent 时钟相差超过 {MAX_SKEW} 秒")
    if not _NONCE_RE.fullmatch(x_agent_nonce):
        raise AuthError("UNAUTHORIZED", "随机数格式错误")
    body = await _read_body(request)
    if not _equal(x_agent_signature, signature(token, x_agent_timestamp, x_agent_nonce, body)):
        raise AuthError("UNAUTHORIZED", "签名不符")                    # 签名不符
    now = _monotonic()
    while _seen and next(iter(_seen.values())) < now - NONCE_TTL:
        _seen.popitem(last=False)
    if x_agent_nonce in _seen:                                           # 重放
        raise AuthError("REPLAYED", f"随机数在 {NONCE_TTL} 秒内重复出现")
    _seen[x_agent_nonce] = now
    # 请求体已经读好并校验过签名，后面的解析直接复用，不再读第二遍
    request.state.uamp_body = body


def raw_body(request: Request) -> bytes:
    body: Any = getattr(request.state, "uamp_body", None)
    return body if isinstance(body, bytes) else b""
