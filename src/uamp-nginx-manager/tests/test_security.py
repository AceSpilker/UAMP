"""security.verified 的单元测试（PUB-018）：签名、时间窗口、防重放、请求体大小上限。

直接用伪造的 Starlette Request 调用认证依赖，不启动服务器。
"""

import asyncio
import hashlib
import hmac
import re
import time

import pytest
from starlette.requests import Request
from support import TOKEN, make_request

from app import errors, security, settings

OTHER_TOKEN = "another-token-0123456789abcdef0123456789"


def signed(body: bytes, nonce: str, offset: int = 0, token: str = TOKEN) -> dict[str, str]:
    """按 Django 客户端的方式准备四个请求头。offset 是时间戳相对当前时间的偏移（秒）。"""
    timestamp = str(int(time.time()) + offset)
    return {
        "x_agent_token": token,
        "x_agent_timestamp": timestamp,
        "x_agent_nonce": nonce,
        "x_agent_signature": security.signature(token, timestamp, nonce, body),
    }


def verify(request: Request, **headers: str | None) -> None:
    """直接调用认证依赖（它是 async 函数），不经过路由。"""
    asyncio.run(security.verified(request, **headers))


def test_valid_signature_passes_and_body_is_kept() -> None:
    body = b'{"content": "# UAMP \\n"}'
    request, stats = make_request(body, chunks=3)
    verify(request, **signed(body, "a" * 32))
    assert security.raw_body(request) == body
    assert stats["received"] == 3            # 请求体只读一遍，后面的解析直接复用


def test_signature_matches_the_django_client_formula() -> None:
    body, nonce = b'{"version_no": 24}', "b" * 32
    timestamp = str(int(time.time()))
    signature = security.signature(TOKEN, timestamp, nonce, body)
    message = b"\n".join(
        [timestamp.encode(), nonce.encode(), hashlib.sha256(body).hexdigest().encode()]
    )
    assert signature == hmac.new(TOKEN.encode(), message, hashlib.sha256).hexdigest()
    assert re.fullmatch(r"[0-9a-f]{64}", signature)


def test_wrong_token_is_unauthorized() -> None:
    body = b"{}"
    with pytest.raises(errors.AuthError) as info:
        verify(make_request(body)[0], **signed(body, "c" * 32, token=OTHER_TOKEN))
    assert (info.value.code, info.value.status) == ("UNAUTHORIZED", 401)
    assert "令牌" in info.value.detail


@pytest.mark.parametrize("missing", ["token", "timestamp", "nonce", "signature"])
def test_missing_header_is_unauthorized(missing: str) -> None:
    body = b"{}"
    headers: dict[str, str | None] = dict(signed(body, "d" * 32))
    headers[f"x_agent_{missing}"] = None
    with pytest.raises(errors.AuthError) as info:
        verify(make_request(body)[0], **headers)
    assert info.value.code == "UNAUTHORIZED"


def test_tampered_body_is_unauthorized_and_does_not_consume_the_nonce() -> None:
    original = b'{"content": "good"}'
    headers = signed(original, "e" * 32)
    with pytest.raises(errors.AuthError) as info:
        verify(make_request(b'{"content": "evil"}')[0], **headers)
    assert info.value.code == "UNAUTHORIZED"       # 签名不符，不是 REPLAYED
    verify(make_request(original)[0], **headers)   # 随机数没有被占用：原样的请求仍然通过


def test_replayed_request_is_rejected() -> None:
    body = b'{"version_no": 24}'
    headers = signed(body, "f" * 32)
    verify(make_request(body)[0], **headers)
    with pytest.raises(errors.AuthError) as info:
        verify(make_request(body)[0], **headers)
    assert (info.value.code, info.value.status) == ("REPLAYED", 401)


@pytest.mark.parametrize("offset", [-62, 62])
def test_timestamp_outside_the_window_is_unauthorized(offset: int) -> None:
    body = b"{}"
    with pytest.raises(errors.AuthError) as info:
        verify(make_request(body)[0], **signed(body, "1" * 32, offset=offset))
    assert info.value.code == "UNAUTHORIZED"
    assert "60 秒" in info.value.detail


@pytest.mark.parametrize("offset", [-59, 59])
def test_timestamp_inside_the_window_passes(offset: int) -> None:
    body = b"{}"
    verify(make_request(body)[0], **signed(body, "1" * 32, offset=offset))


@pytest.mark.parametrize(
    "nonce",
    [
        "ABCDEF0123456789ABCDEF0123456789",       # 大写
        "0123456789abcdef0123456789abcde",        # 31 位
        "0123456789abcdef0123456789abcdef0",      # 33 位
        "zzzz",
    ],
)
def test_malformed_nonce_is_unauthorized(nonce: str) -> None:
    body = b"{}"
    timestamp = str(int(time.time()))
    signature = security.signature(TOKEN, timestamp, nonce, body)
    with pytest.raises(errors.AuthError) as info:
        verify(
            make_request(body)[0],
            x_agent_token=TOKEN,
            x_agent_timestamp=timestamp,
            x_agent_nonce=nonce,
            x_agent_signature=signature,
        )
    assert info.value.code == "UNAUTHORIZED"


@pytest.mark.parametrize("timestamp", ["12ab", "-5", "1.5", "17500000000000", "１７５０００００００"])
def test_malformed_timestamp_is_unauthorized(timestamp: str) -> None:
    body = b"{}"
    nonce = "2" * 32
    with pytest.raises(errors.AuthError) as info:
        verify(
            make_request(body)[0],
            x_agent_token=TOKEN,
            x_agent_timestamp=timestamp,
            x_agent_nonce=nonce,
            x_agent_signature=security.signature(TOKEN, timestamp, nonce, body),
        )
    assert info.value.code == "UNAUTHORIZED"


@pytest.mark.parametrize("signature", ["", "not-a-signature", "0" * 64, "签名"])
def test_bad_signature_is_unauthorized(signature: str) -> None:
    body = b"{}"
    timestamp = str(int(time.time()))
    with pytest.raises(errors.AuthError) as info:
        verify(
            make_request(body)[0],
            x_agent_token=TOKEN,
            x_agent_timestamp=timestamp,
            x_agent_nonce="3" * 32,
            x_agent_signature=signature,
        )
    assert info.value.code == "UNAUTHORIZED"


def test_non_ascii_token_is_unauthorized_not_a_crash() -> None:
    body = b"{}"
    with pytest.raises(errors.AuthError):
        verify(make_request(body)[0], **signed(body, "4" * 32, token="tökén"))
    with pytest.raises(errors.AuthError):
        verify(make_request(body)[0], x_agent_token="令牌")


def test_declared_content_length_over_the_limit_is_rejected_without_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "MAX_CONTENT_BYTES", 16)
    request, stats = make_request(b"", headers=(("content-length", "17"),))
    with pytest.raises(errors.ContentTooLargeError) as info:
        verify(request)
    assert info.value.status == 413
    assert stats["received"] == 0              # 一个字节的请求体都不读


@pytest.mark.parametrize("declared", ["abc", "１７", "-1"])
def test_unreadable_content_length_is_treated_as_too_large(monkeypatch: pytest.MonkeyPatch, declared: str) -> None:
    monkeypatch.setattr(settings, "MAX_CONTENT_BYTES", 16)
    with pytest.raises(errors.ContentTooLargeError):
        verify(make_request(b"", headers=(("content-length", declared),))[0])


def test_streamed_body_is_capped_while_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "MAX_CONTENT_BYTES", 16)
    body = b"x" * 32
    request, stats = make_request(body, chunks=4)
    with pytest.raises(errors.ContentTooLargeError) as info:
        verify(request, **signed(body, "5" * 32))
    assert info.value.status == 413
    assert stats["received"] == 3               # 第三块就超过上限，后面的不再读


def test_body_exactly_at_the_limit_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "MAX_CONTENT_BYTES", 32)
    body = b"x" * 32
    verify(make_request(body, chunks=4)[0], **signed(body, "6" * 32))


def test_nonce_may_be_reused_after_the_replay_window(monkeypatch: pytest.MonkeyPatch) -> None:
    clock = {"now": 1000.0}
    monkeypatch.setattr(security, "_monotonic", lambda: clock["now"])
    security.clear_nonces()
    body = b"{}"
    headers = signed(body, "7" * 32)
    verify(make_request(body)[0], **headers)
    with pytest.raises(errors.AuthError) as info:
        verify(make_request(body)[0], **headers)
    assert info.value.code == "REPLAYED"
    clock["now"] += security.NONCE_TTL + 1
    verify(make_request(body)[0], **headers)    # 5 分钟之后同一个随机数可以再用
    assert len(security._seen) == 1
