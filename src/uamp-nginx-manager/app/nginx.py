"""nginx 操作：版本、master 与 worker 进程、信号、重载验证、日志读取。

Agent 与 nginx 容器共享进程命名空间，所以能直接读 /proc 下它的进程、向 master 发信号。
不执行 nginx -s reload：少启动一个进程，也避免依赖 nginx -s 去解析配置文件。
执行 nginx 只有两处固定形式：这里的 nginx -v 与 staging 里的 nginx -t -c，都是参数列表、不经过 shell。
"""

import json
import logging
import os
import re
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from . import settings
from .errors import NginxError
from .fsutil import atomic_write

logger = logging.getLogger("uamp.agent")

PROC = Path("/proc")                    # 进程信息所在；测试会把它指到一个伪造的目录
VERIFY_TIMEOUT = 5.0                    # 验证窗口：重载是异步的，留出 master 解析配置与拉起 worker 的时间
DEGRADED_TIMEOUT = 1.5                  # 读不到进程信息时的观察窗口
POLL_INTERVAL = 0.2
VERSION_TIMEOUT = 5
LINE_LIMIT = 1000                       # 错误日志接口一次最多返回的行数
_BAD_LEVELS = ("[emerg]", "[alert]")
_RELOAD_MARKER = "reload.json"


@dataclass(frozen=True)
class Snapshot:
    """重载前的现场：master、worker 列表、error.log 的读取偏移。"""

    master_pid: int
    worker_pids: frozenset[int]
    error_log_offset: int


def _clock() -> float:
    return time.monotonic()


def _pause() -> None:
    time.sleep(POLL_INTERVAL)


def local_time(epoch: float | None = None) -> str | None:
    """本地时间（由 TZ 决定，编排文件里传入的是 Asia/Shanghai），格式 YYYY-MM-DD HH:mm:ss。"""
    if epoch is None:
        return None
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(epoch))


def _comm(pid: int | str) -> str:
    try:
        return (PROC / str(pid) / "comm").read_text().strip()
    except OSError:
        return ""


def _stat_fields(pid: int | str) -> list[str] | None:
    """读 /proc/<pid>/stat 中 comm 之后的各字段；进程已消失或读不到时返回 None。"""
    try:
        text = (PROC / str(pid) / "stat").read_text()
        return text[text.rindex(")") + 1 :].split()
    except (OSError, ValueError):
        return None


def _ppid(pid: int | str) -> int:
    fields = _stat_fields(pid)
    return int(fields[1]) if fields and len(fields) > 1 else -1


def _boot_time() -> float | None:
    try:
        with open(PROC / "stat", encoding="ascii", errors="replace") as handle:
            for line in handle:
                if line.startswith("btime "):
                    return float(line.split()[1])
    except (OSError, ValueError, IndexError):
        pass
    return None


def version() -> str | None:
    """nginx -v 的输出形如 "nginx version: nginx/1.30.8"，这里只返回版本号。执行不了或超时返回 None。"""
    try:
        proc = subprocess.run(
            [str(settings.NGINX_BIN), "-v"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=VERSION_TIMEOUT,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    match = re.search(r"nginx/([^\s]+)", proc.stderr + proc.stdout)
    return match.group(1) if match else None


def master_pid() -> int:
    """从 pid 文件读出 master 进程号，并确认它确实是一个还活着的 master：pid 文件过期时防止误杀其他进程。"""
    try:
        pid = int(settings.PID_FILE.read_text().strip())
    except (OSError, ValueError):
        raise NginxError(f"读不到有效的 pid 文件 {settings.PID_FILE}") from None
    if pid <= 0 or _comm(pid) != "nginx":
        raise NginxError(f"pid 文件指向的进程 {pid} 不是 nginx")
    # master 的父进程不会是 nginx；父进程是 nginx 的只能是 worker（pid 文件恰好指向了一个旧 worker）
    if _comm(_ppid(pid)) == "nginx":
        raise NginxError(f"pid 文件指向的进程 {pid} 是 worker 而不是 master")
    return pid


def _running_pid() -> int | None:
    try:
        return master_pid()
    except NginxError:
        return None


def worker_pids(master: int) -> set[int]:
    found: set[int] = set()
    try:
        entries = list(PROC.iterdir())
    except OSError:
        return found
    for entry in entries:
        if entry.name.isdigit() and _comm(entry.name) == "nginx" and _ppid(entry.name) == master:
            found.add(int(entry.name))
    return found


def process_start_time(pid: int) -> float | None:
    """进程的启动时刻（Unix 秒）：开机时刻 + 启动以来的时钟滴答数（/proc/<pid>/stat 的第 22 个字段）。"""
    fields = _stat_fields(pid)
    boot = _boot_time()
    if not fields or len(fields) < 20 or boot is None:
        return None
    try:
        return boot + int(fields[19]) / os.sysconf("SC_CLK_TCK")
    except (ValueError, OSError, ZeroDivisionError):
        return None


def _signal(number: int) -> None:
    pid = master_pid()
    try:
        os.kill(pid, number)
    except ProcessLookupError:
        raise NginxError(f"master 进程 {pid} 已不存在") from None


def reload() -> None:
    _signal(signal.SIGHUP)


def reopen_logs() -> None:
    _signal(signal.SIGUSR1)


def _file_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def snapshot() -> Snapshot:
    pid = master_pid()
    return Snapshot(pid, frozenset(worker_pids(pid)), _file_size(settings.ERROR_LOG))


def read_lines_after(path: Path, offset: int) -> list[str]:
    """读取文件中 offset 之后新增的行。文件读不到，或者比 offset 还短（被轮转、截断）时返回空列表。"""
    try:
        with open(path, "rb") as handle:
            if os.fstat(handle.fileno()).st_size < offset:
                return []
            handle.seek(offset)
            return handle.read().decode("utf-8", "replace").splitlines()
    except OSError:
        return []


def tail_lines(path: Path, limit: int) -> tuple[list[str], bool]:
    """读取文件末尾的 limit 行，返回 (行, 是否还有更早的行没返回)。从尾部按块往前读，不把整个文件读进内存。"""
    limit = max(limit, 1)
    try:
        with open(path, "rb") as handle:
            handle.seek(0, os.SEEK_END)
            position = handle.tell()
            blocks: list[bytes] = []
            newlines = 0
            while position > 0 and newlines <= limit:
                size = min(64 * 1024, position)
                position -= size
                handle.seek(position)
                block = handle.read(size)
                newlines += block.count(b"\n")
                blocks.append(block)
                if sum(len(item) for item in blocks) > 4 * 1024 * 1024:
                    break
    except OSError:
        return [], False
    lines = b"".join(reversed(blocks)).split(b"\n")
    if lines and lines[-1] == b"":
        lines.pop()                   # 文件以换行结尾时最后一个元素是空串
    if position > 0:
        lines = lines[1:]             # 最早的一行是从中间截断的，不完整，丢掉
    truncated = position > 0 or len(lines) > limit
    return [line.decode("utf-8", "replace") for line in lines[-limit:]], truncated


def verify_reload(before: Snapshot, timeout: float = VERIFY_TIMEOUT) -> str | None:
    """返回 None 表示成功，否则返回失败原因。

    - 成功信号：出现了发布前不存在的 worker 进程（nginx 重载成功时会启动一批新 worker 并平滑退出旧 worker）。
    - 失败信号：error.log 在重载之后新增了 [emerg] 或 [alert] 行。配置有误时 nginx master 会记录出错
      文件与行号，并继续用旧配置服务。
    - 读取不到其他容器的进程信息时（例如开发机上未共享进程命名空间，重载前看不到任何 worker），
      退化为"1.5 秒内没有新增 emerg 且日志出现 reconfiguring 即视为成功"。
    """
    observable = bool(before.worker_pids)
    deadline = _clock() + (timeout if observable else DEGRADED_TIMEOUT)
    reconfigured = False
    while True:
        lines = read_lines_after(settings.ERROR_LOG, before.error_log_offset)
        bad = [line.strip() for line in lines if any(level in line for level in _BAD_LEVELS)]
        if bad:
            return bad[-1]            # 新出现的 emerg / alert：新配置未被接受
        if observable:
            if worker_pids(before.master_pid) - before.worker_pids:
                return None           # 出现新的 worker 进程：新配置已加载
            if _comm(before.master_pid) != "nginx":
                return "master 进程在重载过程中消失"
        else:
            # master 先记 reconfiguring、再解析新配置，出错的 emerg 紧随其后：必须观察满整个窗口才能下结论
            reconfigured = reconfigured or any("reconfiguring" in line for line in lines)
        if _clock() >= deadline:
            break
        _pause()
    if not observable:
        return None if reconfigured else f"重载后 {DEGRADED_TIMEOUT} 秒内日志未出现 reconfiguring"
    return f"重载后 {timeout:g} 秒内未观察到新的 worker 进程"


def mark_reloaded() -> None:
    """记住"最近一次由 Agent 完成的重载"。落到状态目录，Agent 单独重启后状态接口仍然拿得到它。"""
    pid = _running_pid()
    started = process_start_time(pid) if pid is not None else None
    record = {"at": time.time(), "master_pid": pid, "master_started": started}
    try:
        atomic_write(settings.STATE_DIR / _RELOAD_MARKER, json.dumps(record).encode("utf-8"))
    except OSError as exc:
        logger.warning("记录重载时间失败: %s", exc)


def last_reload_at(pid: int | None, started: float | None) -> str | None:
    """只在记录属于当前这个 master 进程时才返回：nginx 重启之后，上次重载的时间就没有意义了。"""
    try:
        record = json.loads((settings.STATE_DIR / _RELOAD_MARKER).read_text(encoding="utf-8"))
        recorded = record["master_started"]
        if record["master_pid"] != pid or (recorded is None) != (started is None):
            return None
        if recorded is not None and started is not None and abs(float(recorded) - started) >= 1:
            return None
        return local_time(float(record["at"]))
    except (OSError, ValueError, TypeError, KeyError):
        return None


def status() -> dict[str, Any]:
    """运行状态。nginx 不在运行时如实返回 running=false，不抛异常——状态接口是给后台展示用的。"""
    pid = _running_pid()
    started = process_start_time(pid) if pid is not None else None
    return {
        "running": pid is not None,
        "master_pid": pid,
        "workers": len(worker_pids(pid)) if pid is not None else None,
        "version": version(),
        "started_at": local_time(started),
        "last_reload_at": last_reload_at(pid, started) if pid is not None else None,
    }
