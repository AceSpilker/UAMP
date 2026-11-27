"""文件锁：同一时刻只允许一个发布、回滚或重载。

用 flock（关联到"打开的文件"而不是进程）：Agent 崩溃或被杀时内核自动释放，不会留下残留的锁，
运维也不需要手工清理。锁不等待——拿不到就返回 LOCKED，由 Django 提示稍后重试。
"""

import contextlib
import os
from collections.abc import Generator
from contextlib import contextmanager
from fcntl import LOCK_EX, LOCK_NB, flock
from pathlib import Path

from .errors import LockedError


@contextmanager
def file_lock(path: Path) -> Generator[None, None, None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_RDWR | os.O_CREAT, 0o644)
    try:
        try:
            flock(fd, LOCK_EX | LOCK_NB)
        except BlockingIOError:
            raise LockedError("另一个发布、回滚或重载正在执行") from None
        # 记下持有者，方便运维排查"持续返回 LOCKED"；写不进去也不影响持锁
        with contextlib.suppress(OSError):
            os.ftruncate(fd, 0)
            os.lseek(fd, 0, os.SEEK_SET)
            os.write(fd, f"{os.getpid()}\n".encode())
        yield
    finally:
        os.close(fd)       # 关闭即释放锁
