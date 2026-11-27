"""audit 的单元测试：记录字段、请求来源、时间格式、轮转。"""

import json
import re
import socket
import struct
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from app import audit, settings

TIME = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}")


@pytest.fixture(autouse=True)
def no_request_context() -> Iterator[None]:
    """每个测试从"没有请求上下文"开始，结束时把上下文恢复原样，不串到别的测试。"""
    token = audit._current.set(None)
    yield
    audit._current.reset(token)


def audit_file() -> Path:
    return settings.STATE_DIR / audit.LOG_NAME


def test_log_appends_one_json_object_per_line(live: Path) -> None:
    audit.begin(audit.Peer(pid=0, uid=1000, gid=1000))
    audit.log("publish", ok=True, version_no=24, hash="ab" * 32)
    audit.log("publish", ok=False, rolled_back=True, error="boom")

    raw = audit_file().read_text(encoding="utf-8")
    lines = raw.splitlines()
    assert len(lines) == 2 and raw.endswith("\n")
    assert all(json.loads(line) for line in lines)                   # 一行一条，都能解析

    newest, older = audit.read()                                     # read 新的在前
    assert (newest["action"], newest["ok"], newest["rolled_back"], newest["error"]) == (
        "publish", False, True, "boom",
    )
    assert (older["action"], older["ok"], older["version_no"], older["hash"]) == (
        "publish", True, 24, "ab" * 32,
    )
    assert (older["uid"], older["gid"], older["pid"]) == (1000, 1000, 0)   # 请求来源：socket 对端的 uid、gid
    assert TIME.fullmatch(older["time"])                             # YYYY-MM-DD HH:mm:ss，不带时区标记
    assert isinstance(older["duration_ms"], int)


def test_log_without_a_request_context_records_an_unknown_peer(live: Path) -> None:
    audit.log("reload", ok=True)
    [entry] = audit.read()
    assert (entry["uid"], entry["gid"], entry["pid"], entry["duration_ms"]) == (None, None, None, None)


def test_log_skips_fields_that_are_not_set(live: Path) -> None:
    audit.log("validate", ok=True, error=None, file=None)
    [entry] = audit.read()
    assert "error" not in entry and "file" not in entry


def test_time_is_local_time_of_the_process() -> None:
    # 编排文件把 TZ 设成 Asia/Shanghai：这里只断言"按进程时区取本地时间"，不做 UTC 换算
    assert audit.local_time(1700000000) == time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(1700000000))
    assert audit.local_time(None) is None


def test_log_rotates_at_ten_megabytes_keeping_three_files(live: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audit, "MAX_BYTES", 600)
    for _ in range(30):
        audit.log("status", note="x" * 40)
    names = sorted(path.name for path in settings.STATE_DIR.iterdir())
    assert names == ["audit.log", "audit.log.1", "audit.log.2"]      # 一共保留 3 个文件
    entries = [
        json.loads(line)
        for name in names
        for line in (settings.STATE_DIR / name).read_text(encoding="utf-8").splitlines()
    ]
    assert len(entries) >= 5 and all(entry["action"] == "status" for entry in entries)
    assert all(entry["note"] == "x" * 40 for entry in entries)       # 只挪动文件名，不改内容


def test_read_tolerates_a_missing_or_damaged_log(live: Path) -> None:
    assert audit.read() == []
    audit_file().write_text("not json\n{}\n", encoding="utf-8")
    assert audit.read() == [{}]
    assert audit.read(limit=5) == [{}]


def test_log_survives_an_unwritable_state_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    blocker = tmp_path / "state"
    blocker.write_text("not a directory", encoding="utf-8")
    monkeypatch.setattr(settings, "STATE_DIR", blocker)
    audit.log("publish", ok=True)                                    # 审计写不进去不能让发布失败


class Transport:
    def __init__(self, sock: object) -> None:
        self.sock = sock

    def get_extra_info(self, name: str) -> object:
        return self.sock


class FakeSocket(socket.socket):
    """看得出是 socket.socket，但不真的读选项。"""

    def getsockopt(self, level: int, optname: int, buflen: int = 0) -> bytes:  # type: ignore[override]
        return struct.pack("3i", 0, 1000, 1000)                      # struct ucred：pid、uid、gid


class BrokenSocket(FakeSocket):
    def getsockopt(self, level: int, optname: int, buflen: int = 0) -> bytes:  # type: ignore[override]
        raise OSError("no peer credentials here")


# 替身类里 socket 这个名字一旦被赋值，类体里后面的 socket.xxx 就落到 socket.socket 类上，所以先取出来
_SOCKET_CLASS, _SOL_SOCKET = socket.socket, socket.SOL_SOCKET


class SocketStub:
    """替身 socket 模块：非 Linux 的开发机上没有 SO_PEERCRED，这里统一提供一个。"""

    socket = _SOCKET_CLASS
    SOL_SOCKET = _SOL_SOCKET
    SO_PEERCRED = 42


def test_peer_credentials_are_read_from_the_unix_socket(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(audit, "socket", SocketStub)
    fake, broken = FakeSocket(), BrokenSocket()
    try:
        assert audit.peer_credentials(Transport(fake)) == audit.Peer(pid=0, uid=1000, gid=1000)
        assert audit.peer_credentials(Transport(broken)) == audit.Peer()
    finally:
        fake.close()
        broken.close()
    assert audit.peer_credentials(Transport("not a socket")) == audit.Peer()
    assert audit.peer_credentials(None) == audit.Peer()


def test_peer_credentials_are_unavailable_without_so_peercred(monkeypatch: pytest.MonkeyPatch) -> None:
    class WithoutOption:
        socket = _SOCKET_CLASS
        SOL_SOCKET = _SOL_SOCKET                 # 没有 SO_PEERCRED（非 Linux 的内核）

    fake = FakeSocket()
    try:
        monkeypatch.setattr(audit, "socket", WithoutOption)
        assert audit.peer_credentials(Transport(fake)) == audit.Peer()
    finally:
        fake.close()
