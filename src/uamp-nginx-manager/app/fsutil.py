"""文件操作的公共部分：原子写与哈希。路径一律由调用方（Agent 自己的配置）给出。"""

import contextlib
import logging
import os
import stat
import tempfile
from hashlib import sha256
from pathlib import Path

logger = logging.getLogger("uamp.agent")


def sha256_hex(source: bytes | str | Path) -> str:
    """字节串、文本（按 UTF-8）或文件内容的 SHA-256，小写十六进制。"""
    if isinstance(source, Path):
        source = source.read_bytes()
    elif isinstance(source, str):
        source = source.encode("utf-8")
    return sha256(source).hexdigest()


def fsync_dir(directory: Path) -> None:
    """fsync 目录项，让"改名"这件事在掉电之后也成立。个别文件系统不支持对目录 fsync，此时改名已经完成，只记日志。"""
    try:
        fd = os.open(directory, os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
    except OSError as exc:
        logger.warning("fsync 目录失败（文件已改名完成）: %s: %s", directory, exc)
        return
    try:
        os.fsync(fd)
    except OSError as exc:
        logger.warning("fsync 目录失败（文件已改名完成）: %s: %s", directory, exc)
    finally:
        os.close(fd)


def atomic_write(path: Path, data: bytes) -> None:
    """写临时文件 → fsync → 改名 → fsync 目录。

    改名是原子的：同一目录、同一文件系统上一步覆盖，磁盘上不存在"写了一半"的中间状态。
    共享的是目录而不是单个文件，所以这里替换的是目录里的一个普通文件，不会撞上挂载点。
    """
    directory = path.parent
    directory.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else 0o644
    fd, tmp_name = tempfile.mkstemp(dir=directory, prefix=f".{path.name}.", suffix=".tmp")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as handle:
            handle.write(data)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(tmp, mode)
        os.replace(tmp, path)
    except BaseException:
        # 写入或改名失败时不能把临时文件留在片段目录里
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise
    fsync_dir(directory)
