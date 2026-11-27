"""本机历史文件：被替换下来的旧片段（replaced）、发布成功的新片段（published），以及淘汰与恢复。

历史的权威记录在 Django 的数据库里（含完整内容与版本号），这里只是应急用的离线副本。
文件名：20261125T133004Z-replaced-3ab1c9e0d27f.conf，即 UTC 时间 + 种类 + 内容哈希的前 12 位；
published 另有一个同名的 .json，记录版本号、操作人与结果。
"""

import calendar
import json
import re
import time
from pathlib import Path
from typing import Any

from . import settings
from .audit import local_time
from .fsutil import atomic_write, sha256_hex

_NAME_RE = re.compile(
    r"^(?P<stamp>[0-9]{8}T[0-9]{6}Z)-(?P<kind>replaced|published)-(?P<digest>[0-9a-f]{12})\.(?P<ext>conf|json)$"
)
_STAMP_FORMAT = "%Y%m%dT%H%M%SZ"
_DIGEST_CHARS = 12


def history_dir() -> Path:
    return settings.STATE_DIR / "history"


def _newest_stamp(directory: Path) -> int:
    """目录里已有的最新时间戳（Unix 秒）。读不到时返回 0。"""
    newest = 0
    try:
        paths = list(directory.iterdir())
    except OSError:
        return newest
    for path in paths:
        match = _NAME_RE.match(path.name)
        if match is None:
            continue
        try:
            newest = max(newest, calendar.timegm(time.strptime(match.group("stamp"), _STAMP_FORMAT)))
        except (ValueError, OverflowError):
            continue
    return newest


def _stem(directory: Path, kind: str, digest: str) -> str:
    """生成不重复的文件名主干。

    时间戳取"当前时间"与"目录里最新的时间戳 + 1 秒"中较大的那个：文件名因此严格递增，
    同一秒内的多次发布也分得出先后，淘汰时留下的才是真正最新的那些。
    """
    epoch = max(int(time.time()), _newest_stamp(directory) + 1)
    for offset in range(3600):
        stamp = time.strftime(_STAMP_FORMAT, time.gmtime(epoch + offset))
        if not any((directory / f"{stamp}-{kind}-{digest}.{ext}").exists() for ext in ("conf", "json")):
            return f"{stamp}-{kind}-{digest}"
    raise OSError("历史目录里找不到可用的文件名")


def save_replaced(live: Path) -> Path | None:
    """备份当前线上片段。线上文件不存在时没有东西可备，返回 None（恢复时按"删除"处理）。"""
    directory = history_dir()
    if not live.exists():
        return None
    data = live.read_bytes()
    path = directory / f"{_stem(directory, 'replaced', sha256_hex(data)[:_DIGEST_CHARS])}.conf"
    atomic_write(path, data)
    prune()
    return path


def save_published(content: str, version_no: int, operator: str, action: str = "publish") -> Path:
    """发布成功后保存新片段与它的元数据（版本号、操作人、结果）。"""
    directory = history_dir()
    digest = sha256_hex(content)
    stem = _stem(directory, "published", digest[:_DIGEST_CHARS])
    meta = {
        "version_no": version_no,
        "operator": operator,
        "result": "success",
        "action": action,
        "time": local_time(time.time()),
        "hash": digest,
    }
    atomic_write(directory / f"{stem}.json", (json.dumps(meta, ensure_ascii=False) + "\n").encode("utf-8"))
    path = directory / f"{stem}.conf"
    atomic_write(path, content.encode("utf-8"))
    prune()
    return path


def restore(backup: Path | None, live: Path) -> None:
    """把备份写回线上位置（同样是原子替换）。备份为 None 表示发布前线上没有这个文件：删掉它。"""
    if backup is None:
        live.unlink(missing_ok=True)
        return
    atomic_write(live, backup.read_bytes())


def list_files() -> list[dict[str, Any]]:
    """本机历史文件清单，新的在前。只认按规则命名的文件，运维手工放进去的东西不列出、也不淘汰。"""
    try:
        paths = sorted(history_dir().iterdir())
    except OSError:
        return []
    entries: list[tuple[tuple[int, str], dict[str, Any]]] = []
    for path in paths:
        match = _NAME_RE.fullmatch(path.name)
        if match is None or match.group("ext") != "conf":
            continue
        try:
            stat = path.stat()
            data = path.read_bytes()
        except OSError:
            continue
        entries.append(
            (
                (stat.st_mtime_ns, path.name),
                {
                    "name": path.name,
                    "kind": match.group("kind"),
                    "version_no": _version_no(path.with_suffix(".json")),
                    "hash": sha256_hex(data),
                    "size": stat.st_size,
                    "modified_at": local_time(stat.st_mtime),
                },
            )
        )
    entries.sort(key=lambda item: item[0], reverse=True)
    return [item[1] for item in entries]


def prune(keep: int | None = None) -> list[str]:
    """只保留最新的 keep 个历史文件，其余（最旧的）删除，返回被删的文件名。

    .conf 与它的 .json 都算历史文件；裁到一对的边上时先删 .json 再删 .conf，不让只剩元数据的文件排在前面。
    """
    limit = settings.HISTORY_KEEP if keep is None else keep
    try:
        paths = list(history_dir().iterdir())
    except OSError:
        return []
    managed = [path for path in paths if _NAME_RE.fullmatch(path.name)]
    managed.sort(key=_prune_key, reverse=True)          # 新的在前
    removed: list[str] = []
    for path in managed[max(limit, 0) :]:
        try:
            path.unlink()
        except OSError:
            continue
        removed.append(path.name)
    return removed


def _prune_key(path: Path) -> tuple[str, str, int]:
    """排序键：时间越新越靠前；同一时刻的文件按主干聚在一起，.conf 排在它的 .json 之前。"""
    match = _NAME_RE.fullmatch(path.name)
    assert match is not None
    rank = 1 if match.group("ext") == "conf" else 0
    return (match.group("stamp"), f"{match.group('kind')}-{match.group('digest')}", rank)


def _version_no(meta_path: Path) -> int | None:
    try:
        value = json.loads(meta_path.read_text(encoding="utf-8"))["version_no"]
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return value if isinstance(value, int) and not isinstance(value, bool) else None
