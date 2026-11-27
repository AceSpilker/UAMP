"""测试的公共准备。

不依赖真实的 nginx、root 或 Docker：共享令牌在导入 app 之前写进环境变量；
路径类的配置项在 fixture 里指到临时目录，用完由 monkeypatch 还原。
"""

import os
import sys
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

TESTS = Path(__file__).resolve().parent
for directory in (TESTS, TESTS.parent):
    if str(directory) not in sys.path:
        sys.path.insert(0, str(directory))     # 不管从哪个目录启动 pytest，都能 import app 与 support

os.environ.setdefault("UAMP_AGENT_TOKEN", "unit-test-token-0123456789abcdef0123456789")


@dataclass
class Layout:
    """一套互相独立的临时路径，对应 settings 里的各个路径项。"""

    root: Path
    etc: Path          # UAMP_NGINX_ETC：配置树
    fragment: Path     # UAMP_FRAGMENT_PATH：线上片段
    pid: Path          # UAMP_NGINX_PID_FILE
    error_log: Path    # UAMP_NGINX_ERROR_LOG
    state: Path        # UAMP_STATE_DIR
    bin: Path          # UAMP_NGINX_BIN
    socket: Path       # UAMP_AGENT_SOCKET
    proc: Path         # 伪造的 /proc
    history: Path


@pytest.fixture(autouse=True)
def isolated_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """状态目录永远指到临时目录：任何测试都不会往 /var/lib/uamp-nginx-manager 写东西。"""
    from app import settings

    state = tmp_path / "state"
    monkeypatch.setattr(settings, "STATE_DIR", state)
    return state


@pytest.fixture(autouse=True)
def fresh_nonces() -> Iterator[None]:
    """防重放的随机数记录是进程内状态：每个测试前后都清空，测试之间互不影响。"""
    from app import security

    security.clear_nonces()
    yield
    security.clear_nonces()


@pytest.fixture
def layout(isolated_state: Path, monkeypatch: pytest.MonkeyPatch) -> Layout:
    """把 settings 里所有路径类的配置项指到临时目录，/proc 指到一个伪造的目录。"""
    from app import nginx, settings

    root = isolated_state.parent
    layout = Layout(
        root=root,
        etc=root / "etc" / "nginx",
        fragment=root / "etc" / "nginx" / "uamp" / "uamp.conf",
        pid=root / "run" / "uamp" / "nginx.pid",
        error_log=root / "logs" / "uamp" / "error.log",
        state=isolated_state,
        bin=root / "bin" / "nginx",
        socket=root / "run" / "agent" / "agent.sock",
        proc=root / "proc",
        history=isolated_state / "history",
    )
    targets = {
        "NGINX_ETC": layout.etc,
        "FRAGMENT_PATH": layout.fragment,
        "PID_FILE": layout.pid,
        "ERROR_LOG": layout.error_log,
        "NGINX_BIN": layout.bin,
        "AGENT_SOCKET": layout.socket,
    }
    for name, value in targets.items():
        monkeypatch.setattr(settings, name, value)
    monkeypatch.setattr(nginx, "PROC", layout.proc)
    return layout


@pytest.fixture
def live(layout: Layout) -> Path:
    """线上已经有一个片段（相当于上一次发布的内容），状态目录也已建好。"""
    from support import OLD_FRAGMENT

    layout.state.mkdir(parents=True, exist_ok=True)
    layout.fragment.parent.mkdir(parents=True, exist_ok=True)
    layout.fragment.write_text(OLD_FRAGMENT, encoding="utf-8")
    return layout.fragment
