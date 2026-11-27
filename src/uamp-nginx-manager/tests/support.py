"""测试辅助：构造合法片段、nginx 的替身、伪造的请求，以及不经网络直接调用 ASGI 应用。

测试不启动服务器，也不需要真实的 nginx：nginx 的调用、进程信息与文件系统都用临时目录和替身代替。
"""

import asyncio
import json
import secrets
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from starlette.requests import Request

from app import nginx, security, settings
from app.errors import NginxError

FIXTURES = Path(__file__).resolve().parent / "fixtures"
# 设计文档里真实生成的片段（三条示例规则），内容安全校验必须原样接受
SAMPLE: str = (FIXTURES / "uamp.conf").read_text(encoding="utf-8")
OLD_FRAGMENT = "# UAMP 配置片段（线上旧版本）\n"
TOKEN = settings.AGENT_TOKEN
ACCESS_LOG = "access_log /var/log/uamp/uamp-access.json uamp_json;"


def access_log_line(error_log: Path) -> str:
    """access_log 指令：路径必须是错误日志所在的那个目录（暂存校验改写的正是这个目录）。"""
    return f"access_log {error_log.parent}/uamp-access.json uamp_json;"


def block(
    segment: str = "data",
    target: str = "10.0.0.11:8081",
    rewrite: str | None = "/$1",
    extra: tuple[str, ...] = (),
    access_log: str = ACCESS_LOG,
) -> str:
    """按模板的形态生成一个 location 块；extra 是要插进块里的额外指令行（已带分号）。"""
    lines = [
        f"location ^~ /{segment}/ {{",
        f'    set $uamp_target "{target}";',
    ]
    if rewrite is not None:
        lines.append(f"    rewrite ^/{segment}/(.*)$ {rewrite} break;")
    lines += [
        "    proxy_pass http://$uamp_target;",
        "    proxy_http_version 1.1;",
        "    proxy_set_header Host $http_host;",
        '    proxy_set_header Connection "";',
        "    proxy_connect_timeout 5s;",
        "    proxy_read_timeout 60s;",
        "    proxy_send_timeout 60s;",
        f"    {access_log}",
        *("    " + line for line in extra),
        "}",
    ]
    return "\n".join(lines) + "\n"


class FakeNginx:
    """publisher.nginx 的替身：不读 /proc，也不真的发信号，只记下调用。"""

    NginxError = NginxError

    def __init__(self) -> None:
        self.running = True
        self.reloads = 0
        self.reopens = 0
        self.snapshots = 0
        self.marks = 0
        self.problems: list[str | None] = []     # verify_reload 依次返回其中的值，用完后返回 None
        self.fail_reload = False                  # 发重载信号时 nginx 已经不在了

    def master_pid(self) -> int:
        if not self.running:
            raise NginxError("fake: nginx is not running")
        return 4242

    def snapshot(self) -> nginx.Snapshot:
        self.snapshots += 1
        return nginx.Snapshot(4242, frozenset({101, 102}), 0)

    def reload(self) -> None:
        self.reloads += 1
        if self.fail_reload or not self.running:
            raise NginxError("fake: nginx is not running")

    def reopen_logs(self) -> None:
        self.master_pid()
        self.reopens += 1

    def verify_reload(self, before: nginx.Snapshot) -> str | None:
        return self.problems.pop(0) if self.problems else None

    def mark_reloaded(self) -> None:
        self.marks += 1


def make_request(
    body: bytes = b"", chunks: int = 1, headers: tuple[tuple[str, str], ...] = ()
) -> tuple[Request, dict[str, int]]:
    """伪造一个 Starlette Request：请求体分 chunks 批送达，不带 Content-Length（headers 里可以自己加）。"""
    step = max(1, -(-len(body) // chunks))
    pieces = [body[index : index + step] for index in range(0, len(body), step)] or [b""]
    queue = [
        {"type": "http.request", "body": piece, "more_body": index < len(pieces) - 1}
        for index, piece in enumerate(pieces)
    ]
    stats = {"received": 0}

    async def receive() -> dict[str, Any]:
        stats["received"] += 1
        return queue.pop(0) if queue else {"type": "http.disconnect"}

    scope: dict[str, Any] = {
        "type": "http",
        "method": "POST",
        "path": "/v1/publish",
        "query_string": b"",
        "headers": [(name.lower().encode(), value.encode()) for name, value in headers],
        "scheme": "http",
        "server": ("unix", 0),
        "client": ("", 0),
    }
    return Request(scope, receive), stats     # type: ignore[arg-type]


@dataclass
class Response:
    status: int
    body: dict[str, Any]
    raw: bytes


def dispatch(
    method: str,
    path: str,
    body: bytes = b"",
    *,
    query: str = "",
    signed: bool = True,
    token: str | None = None,
    timestamp: str | None = None,
    nonce: str | None = None,
    content_type: str | None = None,
    swallows: type[Exception] | None = None,
) -> tuple[list[dict[str, Any]], Exception | None]:
    """把一个请求直接交给 ASGI 应用，返回 (应用发出的消息, 被吞掉的异常)。

    默认按 Django 客户端的方式签名，且不带 Content-Type。未处理的异常会被 ServerErrorMiddleware
    重新抛出：swallows 指定期望的异常类型时由这里接住并返回，类型不符则照常抛出。
    """
    from app import main

    token = token or TOKEN
    headers: list[tuple[bytes, bytes]] = [(b"content-length", str(len(body)).encode())]
    if content_type is not None:
        headers.append((b"content-type", content_type.encode()))
    if signed:
        timestamp = timestamp or str(int(time.time()))
        nonce = nonce or secrets.token_hex(16)
        signature = security.signature(token, timestamp, nonce, body)
        headers += [
            (b"x-agent-token", token.encode()),
            (b"x-agent-timestamp", timestamp.encode()),
            (b"x-agent-nonce", nonce.encode()),
            (b"x-agent-signature", signature.encode()),
        ]
    scope: dict[str, Any] = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.3"},
        "http_version": "1.1",
        "method": method,
        "scheme": "http",
        "path": path,
        "raw_path": path.encode(),
        "root_path": "",
        "query_string": query.encode(),
        "headers": headers,
        "client": ("unix", 0),
        "server": ("unix", 0),
    }
    sent: list[dict[str, Any]] = []
    state = {"delivered": False}

    async def run() -> None:
        async def receive() -> dict[str, Any]:
            if state["delivered"]:
                return {"type": "http.disconnect"}
            state["delivered"] = True
            return {"type": "http.request", "body": body, "more_body": False}

        async def send(message: dict[str, Any]) -> None:
            sent.append(message)

        await main.app(scope, receive, send)     # type: ignore[arg-type]

    error: Exception | None = None
    if swallows is None:
        asyncio.run(run())
    else:
        try:
            asyncio.run(run())
        except swallows as exc:
            error = exc
    return sent, error


def to_response(sent: list[dict[str, Any]]) -> Response:
    start = next(message for message in sent if message["type"] == "http.response.start")
    raw = b"".join(
        message.get("body", b"") for message in sent if message["type"] == "http.response.body"
    )
    return Response(start["status"], json.loads(raw) if raw else {}, raw)


def call(*args: Any, **kwargs: Any) -> Response:
    """发一个请求并解析响应；应用有未处理的异常时原样抛出。"""
    sent, _ = dispatch(*args, **kwargs)
    return to_response(sent)
