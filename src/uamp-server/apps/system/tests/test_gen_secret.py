"""scripts/gen_secret.py 的测试：只输出密钥本身、每行一个、长度与字符集正确、--count 受控。

直接以子进程运行脚本（不导入、不连任何外部实例）；断言只看形状，不在测试里保留密钥内容。
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SCRIPT = ROOT / "scripts" / "gen_secret.py"
TOKEN = re.compile(r"^[A-Za-z0-9_-]{64}$")          # secrets.token_urlsafe(48) 固定 64 个字符


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args], capture_output=True, text=True, cwd=str(ROOT), timeout=30,
    )


def test_prints_one_token_per_line():
    done = run("--count", "3")
    assert done.returncode == 0 and done.stderr == ""
    lines = done.stdout.splitlines()
    assert len(lines) == 3
    assert all(TOKEN.fullmatch(line) for line in lines)
    assert len(set(lines)) == 3                                                 # 每个密钥都不同


def test_defaults_to_a_single_token():
    done = run()
    assert done.returncode == 0 and len(done.stdout.splitlines()) == 1


def test_short_option_is_supported():
    done = run("-n", "2")
    assert done.returncode == 0 and len(done.stdout.splitlines()) == 2


def test_rejects_non_positive_count():
    assert run("--count", "0").returncode == 2
    assert run("--count", "-3").returncode == 2
