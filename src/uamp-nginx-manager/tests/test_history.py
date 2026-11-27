"""history 的单元测试：备份、恢复、清单与淘汰。"""

from __future__ import annotations

import json
import os
import re
import time as real_time
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from support import OLD_FRAGMENT

from app import history, settings
from app.fsutil import sha256_hex

if TYPE_CHECKING:  # Layout 只用于类型标注：运行期不再导入一遍 conftest
    from conftest import Layout

STAMP = r"[0-9]{8}T[0-9]{6}Z"
NOW = 1_800_000_000.0


class FrozenTime:
    """替身 time 模块：time() 固定不动，其余交给真正的 time。

    history 调用的是 time.time()，所以这里必须有一个叫 time 的方法；类体里这个名字被它占了，
    真正的模块只能用别名 real_time 引用。
    """

    strptime = staticmethod(real_time.strptime)

    def __init__(self, now: float) -> None:
        self.now = now

    def time(self) -> float:
        return self.now

    def gmtime(self, seconds: float | None = None) -> real_time.struct_time:
        return real_time.gmtime(self.now if seconds is None else seconds)

    def strftime(self, format: str, value: real_time.struct_time | None = None) -> str:
        return real_time.strftime(format, value or real_time.gmtime(self.now))


def names(pattern: str = "*") -> list[str]:
    directory = history.history_dir()
    return sorted(path.name for path in directory.glob(pattern)) if directory.is_dir() else []


def touch(name: str, mtime: int, text: str = "x") -> Path:
    path = history.history_dir() / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    os.utime(path, (mtime, mtime))
    return path


# ---------- 保存与恢复 ----------


def test_save_replaced_keeps_the_old_fragment_under_a_dated_name(live: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(history, "time", FrozenTime(NOW))
    backup = history.save_replaced(live)
    assert backup is not None
    assert backup.parent == history.history_dir()
    # 文件名：UTC 时间（带 Z）+ replaced + 内容哈希的前 12 位
    assert backup.name == (
        real_time.strftime("%Y%m%dT%H%M%SZ", real_time.gmtime(NOW))
        + "-replaced-"
        + sha256_hex(OLD_FRAGMENT)[:12]
        + ".conf"
    )
    assert re.fullmatch(STAMP + r"-replaced-[0-9a-f]{12}\.conf", backup.name)
    assert backup.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT                # 线上文件原样不动


def test_save_replaced_has_nothing_to_back_up_without_a_live_file(layout: Layout) -> None:
    assert history.save_replaced(layout.fragment) is None


def test_save_published_writes_the_content_and_its_metadata(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(history, "time", FrozenTime(NOW))
    content = "# UAMP 自动生成\nlocation ^~ /data/ {\n    # …\n}\n"
    path = history.save_published(content, 24, "uamp-server")
    assert path.parent == history.history_dir()
    assert path.name == (
        real_time.strftime("%Y%m%dT%H%M%SZ", real_time.gmtime(NOW))
        + "-published-"
        + sha256_hex(content)[:12]
        + ".conf"
    )
    assert path.read_text(encoding="utf-8") == content
    meta = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    assert meta == {
        "version_no": 24,
        "operator": "uamp-server",
        "result": "success",
        "action": "publish",
        "time": history.local_time(NOW),          # 本地时间（容器时区），不带时区标记
        "hash": sha256_hex(content),
    }


def test_file_names_are_unique_and_increasing_even_within_one_second(live: Path) -> None:
    first = history.save_replaced(live)
    second = history.save_replaced(live)                 # 同一秒内、同样的内容
    third = history.save_published("# new\n", 2, "uamp-server")
    assert first is not None and second is not None
    assert len({first.name, second.name, third.name}) == 3
    assert first.name < second.name < third.name         # 文件名按时间递增


def test_restore_writes_the_backup_back_without_leaving_temp_files(live: Path) -> None:
    backup = history.save_replaced(live)
    assert backup is not None
    live.write_text("something new", encoding="utf-8")
    history.restore(backup, live)
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert [path.name for path in live.parent.iterdir()] == ["uamp.conf"]


def test_restore_without_a_backup_removes_the_installed_file(live: Path) -> None:
    history.restore(None, live)
    assert not live.exists()


# ---------- 清单与淘汰 ----------


def test_list_files_is_newest_first_and_only_lists_history_files() -> None:
    touch("20260101T000000Z-replaced-aaaaaaaaaaaa.conf", 1000, "# old\n")
    published = touch("20260102T000000Z-published-0123456789ab.conf", 2000, "# v24")
    touch("20260102T000000Z-published-0123456789ab.json", 2000, '{"version_no": 24, "operator": "uamp-server"}')
    touch("20260103T000000Z-published-000000000000.json", 3000)        # 只剩元数据：不列出
    touch("operator-notes.txt", 4000)                                  # 运维手工放的：不列出
    touch("README.md", 5000)
    os.utime(published, (2000, 2000))

    files = history.list_files()
    assert [entry["name"] for entry in files] == [
        "20260102T000000Z-published-0123456789ab.conf",
        "20260101T000000Z-replaced-aaaaaaaaaaaa.conf",
    ]
    first, second = files
    assert first == {
        "name": "20260102T000000Z-published-0123456789ab.conf",
        "kind": "published",
        "version_no": 24,
        "hash": sha256_hex("# v24"),
        "size": len(b"# v24"),
        "modified_at": history.local_time(2000),
    }
    assert (second["kind"], second["version_no"], second["hash"]) == ("replaced", None, sha256_hex("# old\n"))


def test_list_files_is_empty_before_any_publish(layout: Layout) -> None:
    assert history.list_files() == []


def test_prune_keeps_the_newest_files_and_drops_the_oldest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "HISTORY_KEEP", 4)
    oldest, older, newer, newest = (f"2026010{day}T000000Z" for day in (1, 2, 3, 4))
    touch(f"{oldest}-replaced-111111111111.conf", 1)
    touch(f"{older}-published-222222222222.conf", 2)
    touch(f"{older}-published-222222222222.json", 2, '{"version_no": 23}')
    touch(f"{newer}-replaced-333333333333.conf", 3)
    touch(f"{newest}-published-444444444444.conf", 4)
    touch(f"{newest}-published-444444444444.json", 4, '{"version_no": 24}')
    touch("operator-notes.txt", 9)                                     # 不归 Agent 管，不淘汰

    removed = history.prune()
    # .conf 与它的 .json 各算一个文件，上限 4 个；正好裁在 older 这一对的中间：先舍去元数据，留下还有用的内容
    assert removed == [f"{older}-published-222222222222.json", f"{oldest}-replaced-111111111111.conf"]
    assert names() == [
        f"{older}-published-222222222222.conf",
        f"{newer}-replaced-333333333333.conf",
        f"{newest}-published-444444444444.conf",
        f"{newest}-published-444444444444.json",
        "operator-notes.txt",                                              # 不归 Agent 管的文件留在原地
    ]
    assert (history.history_dir() / "operator-notes.txt").exists()
    kept = {entry["name"]: entry for entry in history.list_files()}
    assert kept[f"{older}-published-222222222222.conf"]["version_no"] is None    # 元数据已淘汰，内容仍在
    assert kept[f"{newest}-published-444444444444.conf"]["version_no"] == 24


def test_prune_removes_whole_pairs_when_the_boundary_falls_between_them(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "HISTORY_KEEP", 2)
    for day in (1, 2):
        stamp = f"2026010{day}T000000Z"
        touch(f"{stamp}-published-{day:012d}.conf", day)
        touch(f"{stamp}-published-{day:012d}.json", day)
    assert history.prune() == [
        "20260101T000000Z-published-000000000001.conf",
        "20260101T000000Z-published-000000000001.json",
    ]
    assert names() == [
        "20260102T000000Z-published-000000000002.conf",
        "20260102T000000Z-published-000000000002.json",
    ]


def test_prune_uses_uamp_history_keep(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "HISTORY_KEEP", 1)
    touch("20260101T000000Z-replaced-aaaaaaaaaaaa.conf", 1)
    touch("20260102T000000Z-replaced-bbbbbbbbbbbb.conf", 2)
    assert history.prune() == ["20260101T000000Z-replaced-aaaaaaaaaaaa.conf"]
    assert names() == ["20260102T000000Z-replaced-bbbbbbbbbbbb.conf"]


def test_saving_prunes_automatically_and_keeps_the_latest_version(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "HISTORY_KEEP", 2)
    for version in (1, 2, 3):
        history.save_published(f"# v{version}\n", version, "uamp-server")
    remaining = names("*.conf")
    assert len(remaining) == 1 and len(names("*.json")) == 1
    assert (history.history_dir() / remaining[0]).read_text(encoding="utf-8") == "# v3\n"
    files = history.list_files()
    assert len(files) == 1 and files[0]["version_no"] == 3
