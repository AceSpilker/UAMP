"""本机审计日志：audit.log，一行一条 JSON，只追加。

每次操作记录：时间（按容器的 TZ，即北京时间）、操作类型、请求来源（socket 对端的 uid、gid、pid）、
结果、耗时、失败原因、是否触发回滚。权威的发布记录在 Django 的数据库里，这里是应急排查用的本机副本。

哪些请求会写进来：校验、发布、回滚、重载、重开日志这五类操作不论成败都记；任何接口上被拒绝的请求
（未通过认证、超过大小上限、内容不合法……）也都记。只读查询成功时不记——后台每 10 秒就会刷新一次
状态，记下来只会把真正的发布记录挤出保留范围。
"""

import contextvars
import json
import logging
import os
import socket
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import settings

logger = logging.getLogger("uamp.agent")

MAX_BYTES = 10 * 1024 * 1024       # 超过 10MB 时轮转
KEEP_FILES = 3                     # 轮转后一共保留 3 个文件：audit.log、audit.log.1、audit.log.2
LOG_NAME = "audit.log"

_lock = threading.Lock()


@dataclass(frozen=True)
class Peer:
    """socket 对端的身份。调用方在另一个进程命名空间里时读不到它的进程号，pid 恒为 0，所以请求来源以 uid、gid 为准。"""

    pid: int | None = None
    uid: int | None = None
    gid: int | None = None


def peer_credentials(transport: Any) -> Peer:
    """从已接受的连接上读对端身份（SO_PEERCRED）。不是 Linux 的 Unix socket、或读不到时三项都是 None。"""
    sock = transport.get_extra_info("socket") if transport is not None else None
    level, option = getattr(socket, "SOL_SOCKET", None), getattr(socket, "SO_PEERCRED", None)
    if not isinstance(sock, socket.socket) or level is None or option is None:
        return Peer()
    try:
        pid, uid, gid = struct.unpack("3i", sock.getsockopt(level, option, 12))
    except (OSError, struct.error):
        return Peer()
    return Peer(pid=pid, uid=uid, gid=gid)


def local_time(epoch: float | None = None) -> str | None:
    """本地时间（由 TZ 决定，编排文件里传入的是 Asia/Shanghai），格式 YYYY-MM-DD HH:mm:ss，不带时区标记。"""
    if epoch is None:
        return None
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(epoch))


@dataclass(frozen=True)
class _Context:
    peer: Peer
    started: float


# 每个请求一份：认证依赖在请求开始时写入，之后在这个请求的线程里写审计都能拿到
_current: contextvars.ContextVar[_Context | None] = contextvars.ContextVar("uamp_audit_context", default=None)


def begin(peer: Peer | None) -> None:
    _current.set(_Context(peer or Peer(), time.monotonic()))


def log(action: str, ok: bool = True, **fields: Any) -> None:
    """追加一条记录。审计写不进去（磁盘满、只读）时不能反过来让已经成功的发布变成失败，只向容器日志报错。"""
    context = _current.get()
    entry: dict[str, Any] = {
        "time": local_time(time.time()),
        "action": action,
        "uid": context.peer.uid if context else None,
        "gid": context.peer.gid if context else None,
        "pid": context.peer.pid if context else None,
        "ok": ok,
        "duration_ms": int((time.monotonic() - context.started) * 1000) if context else None,
    }
    for key, value in fields.items():
        if value is not None:
            entry[key] = value
    # json.dumps 会把换行等转义掉，保证一行一条
    line = json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n"
    _append(settings.STATE_DIR / LOG_NAME, line)


def read(limit: int | None = None) -> list[dict[str, Any]]:
    """读回审计记录，新的在前；给测试与自检用。"""
    try:
        lines = (settings.STATE_DIR / LOG_NAME).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    entries: list[dict[str, Any]] = []
    for line in reversed(lines):
        try:
            entries.append(json.loads(line))
        except ValueError:
            continue
    return entries if limit is None else entries[:limit]


def _append(path: Path, line: str) -> None:
    with _lock:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            try:
                size = path.stat().st_size
            except FileNotFoundError:
                size = 0                    # 首次写入：日志文件还不存在，谈不上轮转
            if size >= MAX_BYTES:
                _rotate(path)
            with open(path, "a", encoding="utf-8") as handle:
                handle.write(line)
        except OSError as exc:
            logger.error("写审计日志失败: %s", exc)


def _rotate(path: Path) -> None:
    """audit.log → audit.log.1 → audit.log.2，更旧的丢弃。只挪动文件名，不改任何内容。"""
    # 只往后挪到第 KEEP_FILES - 1 份为止：最旧的那一份被前一份改名覆盖掉。再往后挪就会多出第 4 个文件
    for index in range(KEEP_FILES - 2, 0, -1):
        source = path.with_name(f"{path.name}.{index}")
        if source.exists():
            os.replace(source, path.with_name(f"{path.name}.{index + 1}"))
    os.replace(path, path.with_name(f"{path.name}.1"))
