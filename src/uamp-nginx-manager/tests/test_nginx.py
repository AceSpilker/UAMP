"""nginx 的单元测试：master / worker 进程识别、信号、重载验证（含退化模式）、日志读取。

/proc 换成一个伪造的目录，os.kill 换成记录器，nginx -v 换成替身：
测试不接触真实进程，也不执行 nginx。
"""

from __future__ import annotations

import json
import shutil
import signal
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest

from app import nginx, settings
from app.errors import NginxError

if TYPE_CHECKING:  # Layout 只用于类型标注：运行期不再导入一遍 conftest
    from conftest import Layout

BOOT = 1700000000          # 伪造的开机时刻（Unix 秒）
MASTER = 100               # 伪造的 master 进程号


def write_process(root: Path, pid: int, comm: str, ppid: int, starttime: int = 0) -> None:
    """伪造 /proc/<pid>/comm 与 /proc/<pid>/stat。

    stat 在 comm 之后依次是第 3 个字段起的各字段：state、ppid、17 个占位、启动以来的时钟滴答数（第 22 个字段）。
    """
    directory = root / str(pid)
    directory.mkdir(parents=True)
    (directory / "comm").write_text(comm + "\n", encoding="ascii")
    fields = ["S", str(ppid)] + ["0"] * 17 + [str(starttime), "0", "0"]
    (directory / "stat").write_text(f"{pid} ({comm}) " + " ".join(fields) + "\n", encoding="ascii")


def write_pid(layout: Layout, pid: int | str) -> None:
    layout.pid.parent.mkdir(parents=True, exist_ok=True)
    layout.pid.write_text(f"{pid}\n", encoding="ascii")


def append_log(layout: Layout, text: str) -> None:
    layout.error_log.parent.mkdir(parents=True, exist_ok=True)
    with open(layout.error_log, "a", encoding="utf-8") as handle:
        handle.write(text)


def recording_kill(sent: list[tuple[int, int]]) -> Callable[[int, int], None]:
    """os.kill 的替身：只记下 (进程号, 信号)，不真的发信号。"""

    def kill(pid: int, number: int) -> None:
        sent.append((pid, number))

    return kill


def worker_generations(*generations: set[int]) -> Callable[[int], set[int]]:
    """worker_pids 的替身：依次返回 generations 里的每一代，用完后一直返回最后一代。"""
    pending = list(generations)

    def workers(_master: int) -> set[int]:
        return pending.pop(0) if len(pending) > 1 else pending[0]

    return workers


@pytest.fixture
def proc(layout: Layout) -> Path:
    """伪造的 /proc：一个 master（100）、它的两个 worker（101、102）和一个无关进程（200）。"""
    root = layout.proc
    root.mkdir()
    (root / "stat").write_text("cpu  1 2 3\nintr 0\nbtime 1700000000\nprocesses 5\n", encoding="ascii")
    write_process(root, 100, "nginx", 0)                    # master：父进程是 0
    write_process(root, 101, "nginx", 100, starttime=200)   # 两个 worker
    write_process(root, 102, "nginx", 100, starttime=200)
    write_process(root, 200, "bash", 1)                     # 无关进程
    return root


@pytest.fixture
def running(layout: Layout) -> int:
    """pid 文件指向伪造的 master：nginx "在运行"。"""
    write_pid(layout, MASTER)
    return MASTER


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    """假时钟：每"睡"一次前进一个轮询间隔。验证窗口靠它推进，测试不必真的等待。"""
    ticks = {"tick": 0, "pauses": 0}
    monkeypatch.setattr(nginx, "_clock", lambda: ticks["tick"] * nginx.POLL_INTERVAL)

    def pause() -> None:
        ticks["tick"] += 1
        ticks["pauses"] += 1

    monkeypatch.setattr(nginx, "_pause", pause)
    return ticks


# ---------- master 与 worker ----------


def test_master_pid_comes_from_the_pid_file(proc: Path, running: int) -> None:
    assert nginx.master_pid() == running


@pytest.mark.parametrize("pid", [101, 200, 999, 0])
def test_master_pid_refuses_anything_that_is_not_a_live_master(
    proc: Path, layout: Layout, pid: int
) -> None:
    write_pid(layout, pid)              # 依次是：worker、别的程序、不存在的进程、无效的进程号
    with pytest.raises(NginxError) as info:
        nginx.master_pid()
    assert info.value.code == "NGINX_NOT_RUNNING"


def test_master_pid_needs_a_readable_pid_file(proc: Path, layout: Layout) -> None:
    with pytest.raises(NginxError):
        nginx.master_pid()                               # 没有 pid 文件
    write_pid(layout, "not a number")
    with pytest.raises(NginxError):
        nginx.master_pid()


def test_worker_pids_lists_only_the_children_of_the_master(proc: Path) -> None:
    assert nginx.worker_pids(100) == {101, 102}
    assert nginx.worker_pids(200) == set()
    assert nginx.worker_pids(404) == set()


def test_snapshot_records_master_workers_and_log_offset(proc: Path, running: int, layout: Layout) -> None:
    append_log(layout, "one\ntwo\n")
    assert nginx.snapshot() == nginx.Snapshot(running, frozenset({101, 102}), len(b"one\ntwo\n"))


# ---------- 版本与状态 ----------


def test_version_is_parsed_from_nginx_v(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def fake_run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        seen.update(argv=argv, **kwargs)
        return subprocess.CompletedProcess(argv, 0, "", "nginx version: nginx/1.30.8\n")

    monkeypatch.setattr(nginx.subprocess, "run", fake_run)
    assert nginx.version() == "1.30.8"
    assert seen["argv"] == [str(settings.NGINX_BIN), "-v"]
    assert seen.get("shell") is None                        # 参数列表调用，不经过 shell


def test_version_is_unknown_when_nginx_cannot_run(monkeypatch: pytest.MonkeyPatch) -> None:
    def missing(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        raise FileNotFoundError(argv[0])

    monkeypatch.setattr(nginx.subprocess, "run", missing)
    assert nginx.version() is None


def test_status_reports_a_running_master(
    proc: Path, running: int, layout: Layout, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(nginx, "version", lambda: "1.30.8")
    assert nginx.status() == {
        "running": True,
        "master_pid": running,
        "workers": 2,
        "version": "1.30.8",
        "started_at": nginx.local_time(BOOT),
        "last_reload_at": None,
    }


def test_status_reports_not_running_instead_of_raising(
    proc: Path, layout: Layout, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(nginx, "version", lambda: None)
    assert nginx.status() == {
        "running": False,
        "master_pid": None,
        "workers": None,
        "version": None,
        "started_at": None,
        "last_reload_at": None,
    }


def test_last_reload_is_remembered_for_the_current_master_only(
    proc: Path, running: int, layout: Layout
) -> None:
    nginx.mark_reloaded()
    marker = json.loads((layout.state / "reload.json").read_text(encoding="utf-8"))
    assert (marker["master_pid"], marker["master_started"]) == (running, BOOT)
    started = nginx.process_start_time(running)
    assert started is not None and BOOT <= started < BOOT + 5      # 开机时刻 + 启动以来的滴答数（这里是 0）
    assert nginx.last_reload_at(running, started) is not None
    assert nginx.last_reload_at(101, None) is None                 # nginx 重启过：换了一个 master
    assert nginx.last_reload_at(running, started + 5) is None      # 同一个进程号，但不是同一个进程
    shutil.rmtree(layout.state)
    assert nginx.last_reload_at(running, started) is None          # 记录丢了就当作没重载过


# ---------- 信号 ----------


@pytest.fixture
def killed(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, int]]:
    """发出去的信号：os.kill 换成记录器，测试不碰任何真实进程。"""
    sent: list[tuple[int, int]] = []
    monkeypatch.setattr(nginx.os, "kill", recording_kill(sent))
    return sent


def test_reload_and_reopen_logs_signal_the_master(
    proc: Path, running: int, killed: list[tuple[int, int]]
) -> None:
    nginx.reload()
    nginx.reopen_logs()
    assert killed == [(running, signal.SIGHUP), (running, signal.SIGUSR1)]   # 直接发信号，不执行 nginx -s


def test_nothing_is_signalled_without_a_verified_master(
    proc: Path, layout: Layout, killed: list[tuple[int, int]]
) -> None:
    with pytest.raises(NginxError):
        nginx.reload()                                       # 没有 pid 文件
    write_pid(layout, 200)                                   # pid 文件指向的不是 nginx
    with pytest.raises(NginxError):
        nginx.reopen_logs()
    assert killed == []


def test_a_master_that_vanished_is_reported_as_not_running(
    proc: Path, running: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    def gone(pid: int, number: int) -> None:
        raise ProcessLookupError

    monkeypatch.setattr(nginx.os, "kill", gone)
    with pytest.raises(NginxError) as info:
        nginx.reload()
    assert info.value.code == "NGINX_NOT_RUNNING"


# ---------- 重载验证 ----------


def test_verify_succeeds_once_new_workers_appear(
    proc: Path, running: int, layout: Layout, clock: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    append_log(layout, "old lines\n")
    before = nginx.snapshot()
    assert before.worker_pids == frozenset({101, 102})
    # 前两次查询还是旧 worker，第三次出现新 worker
    monkeypatch.setattr(nginx, "worker_pids", worker_generations({101, 102}, {101, 102}, {101, 102, 103}))
    assert nginx.verify_reload(before) is None
    assert clock["pauses"] == 2


def test_verify_fails_on_a_new_emerg_line(proc: Path, running: int, layout: Layout, clock: dict[str, int]) -> None:
    before = nginx.snapshot()
    emerg = '2026/11/25 21:30:00 [emerg] 100#100: unknown directive "x" in /etc/nginx/uamp/uamp.conf:12'
    append_log(
        layout,
        "2026/11/25 21:30:00 [notice] 100#100: signal 1 (SIGHUP) received, reconfiguring\n" + emerg + "\n",
    )
    assert nginx.verify_reload(before) == emerg
    assert clock["pauses"] == 0                              # 一出现 emerg 立即判定失败


def test_verify_fails_on_a_new_alert_line(proc: Path, running: int, layout: Layout, clock: dict[str, int]) -> None:
    before = nginx.snapshot()
    append_log(layout, "nginx: [alert] could not open error log file\n")
    assert nginx.verify_reload(before) == "nginx: [alert] could not open error log file"
    assert clock["pauses"] == 0


def test_lines_before_the_reload_are_ignored(
    proc: Path, running: int, layout: Layout, clock: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    append_log(layout, "2026/11/25 21:00:00 [emerg] an old problem from long ago\n")
    before = nginx.snapshot()
    monkeypatch.setattr(nginx, "worker_pids", worker_generations({101, 103}))
    assert nginx.verify_reload(before) is None


def test_verify_times_out_without_new_workers(
    proc: Path, running: int, layout: Layout, clock: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    before = nginx.snapshot()
    monkeypatch.setattr(nginx, "worker_pids", worker_generations({101, 102}))
    assert nginx.verify_reload(before) == "重载后 5 秒内未观察到新的 worker 进程"
    assert 24 <= clock["pauses"] <= 26                      # 观察满 5 秒的验证窗口


def test_verify_reports_a_master_that_disappeared(
    proc: Path, running: int, layout: Layout, clock: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    before = nginx.snapshot()
    monkeypatch.setattr(nginx, "worker_pids", worker_generations(set()))
    shutil.rmtree(proc / str(running))
    assert nginx.verify_reload(before) == "master 进程在重载过程中消失"


def test_degraded_mode_trusts_the_log_when_workers_are_not_observable(
    proc: Path, running: int, layout: Layout, clock: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(nginx, "worker_pids", worker_generations(set()))   # 读不到其他容器的进程信息
    before = nginx.snapshot()
    append_log(layout, "2026/11/25 21:30:00 [notice] 100#100: signal 1 (SIGHUP) received, reconfiguring\n")
    assert nginx.verify_reload(before) is None
    assert clock["pauses"] == 8                             # 观察满 1.5 秒


def test_degraded_mode_fails_without_reconfiguring_in_the_log(
    proc: Path, running: int, layout: Layout, clock: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(nginx, "worker_pids", worker_generations(set()))
    before = nginx.snapshot()
    append_log(layout, "nothing interesting\n")
    assert nginx.verify_reload(before) == "重载后 1.5 秒内日志未出现 reconfiguring"


def test_degraded_mode_waits_the_whole_window_before_declaring_success(
    proc: Path, running: int, layout: Layout, clock: dict[str, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    # master 先记 reconfiguring 再解析新配置，出错的 emerg 紧随其后：见到 reconfiguring 不能立刻算成功
    monkeypatch.setattr(nginx, "worker_pids", worker_generations(set()))
    before = nginx.snapshot()
    append_log(layout, "signal 1 (SIGHUP) received, reconfiguring\n")
    read_lines_after = nginx.read_lines_after

    def late_failure(path: Path, offset: int) -> list[str]:
        lines = read_lines_after(path, offset)
        if clock["tick"] >= 3:
            lines.append("nginx: [emerg] the config is bad after all")
        return lines

    monkeypatch.setattr(nginx, "read_lines_after", late_failure)
    assert nginx.verify_reload(before) == "nginx: [emerg] the config is bad after all"
    assert clock["pauses"] == 3


# ---------- 日志读取 ----------


def test_read_lines_after_returns_only_new_lines(layout: Layout) -> None:
    append_log(layout, "one\ntwo\n")
    offset = layout.error_log.stat().st_size
    append_log(layout, "three\n")
    assert nginx.read_lines_after(layout.error_log, offset) == ["three"]
    assert nginx.read_lines_after(layout.error_log, 0) == ["one", "two", "three"]
    assert nginx.read_lines_after(layout.error_log, 10_000) == []    # 日志被轮转后比偏移还短
    assert nginx.read_lines_after(layout.root / "missing.log", 0) == []


def test_tail_lines_reads_the_end_of_the_file(layout: Layout) -> None:
    lines = [f"line {number}" for number in range(1, 11)]
    append_log(layout, "".join(line + "\n" for line in lines))
    assert nginx.tail_lines(layout.error_log, 3) == (lines[-3:], True)
    assert nginx.tail_lines(layout.error_log, 10) == (lines, False)
    assert nginx.tail_lines(layout.error_log, 1000) == (lines, False)
    assert nginx.tail_lines(layout.error_log, 0) == (["line 10"], True)


def test_tail_lines_reads_backwards_in_chunks(layout: Layout) -> None:
    lines = [f"{number:05d} " + "x" * 90 for number in range(800)]    # 约 76 KB，超过一次读取的块大小
    append_log(layout, "".join(line + "\n" for line in lines))
    assert nginx.tail_lines(layout.error_log, 5) == (lines[-5:], True)


def test_tail_lines_handles_a_missing_file_and_a_missing_final_newline(layout: Layout) -> None:
    assert nginx.tail_lines(layout.error_log, 5) == ([], False)
    append_log(layout, "a\nb\nc")
    assert nginx.tail_lines(layout.error_log, 2) == (["b", "c"], True)
    assert nginx.tail_lines(layout.error_log, 5) == (["a", "b", "c"], False)
