"""publisher 的单元测试（PUB-005 / PUB-011 / PUB-013）：发布流程与各类失败的处理。

文件系统、备份与文件锁都是真的（临时目录），只把暂存校验和 nginx 换成替身。
"""

from __future__ import annotations

import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from support import OLD_FRAGMENT, FakeNginx, access_log_line, block

from app import errors, history, locking, publisher, settings
from app.fsutil import sha256_hex

if TYPE_CHECKING:  # Layout 只用于类型标注：运行期不再导入一遍 conftest
    from conftest import Layout

HAPPY_STEPS = [("validate", True), ("backup", True), ("install", True), ("reload", True), ("verify", True)]
AuditLog = list[dict[str, Any]]


@pytest.fixture
def content() -> str:
    return block(access_log=access_log_line(settings.ERROR_LOG))


@pytest.fixture
def fake(monkeypatch: pytest.MonkeyPatch) -> FakeNginx:
    fake = FakeNginx()
    monkeypatch.setattr(publisher, "nginx", fake)
    return fake


@pytest.fixture
def validated(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    """暂存校验的替身：一律通过，只记下校验过的内容。"""
    seen: list[str] = []
    monkeypatch.setattr(publisher.staging, "validate", seen.append)
    return seen


@pytest.fixture
def audit_log(monkeypatch: pytest.MonkeyPatch) -> AuditLog:
    entries: AuditLog = []

    def record(action: str, ok: bool, **fields: Any) -> None:
        entries.append({"action": action, "ok": ok, **fields})

    monkeypatch.setattr(publisher.audit, "log", record)
    return entries


def history_files(pattern: str) -> list[str]:
    directory = history.history_dir()
    return sorted(path.name for path in directory.glob(pattern)) if directory.is_dir() else []


def publish(content: str) -> dict[str, Any]:
    return publisher.publish(content, 24, "uamp-server", sha256_hex(content))


def raising(exc: BaseException) -> Callable[..., None]:
    def call(*args: Any, **kwargs: Any) -> None:
        raise exc

    return call


# ---------- 成功 ----------


def test_publish_success(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str
) -> None:
    result = publish(content)
    assert live.read_text(encoding="utf-8") == content
    assert [path.name for path in live.parent.iterdir()] == ["uamp.conf"]        # 没有留下临时文件
    assert result["version_no"] == 24
    assert result["content_hash"] == sha256_hex(content)
    assert result["rolled_back"] is False
    assert [(step["step"], step["ok"]) for step in result["steps"]] == HAPPY_STEPS

    replaced = history_files("*-replaced-*.conf")
    assert len(replaced) == 1
    assert (history.history_dir() / replaced[0]).read_text(encoding="utf-8") == OLD_FRAGMENT
    assert result["steps"][1]["file"] == replaced[0]
    published = history_files("*-published-*.conf")
    assert len(published) == 1
    assert (history.history_dir() / published[0]).read_text(encoding="utf-8") == content
    meta = json.loads((history.history_dir() / published[0]).with_suffix(".json").read_text(encoding="utf-8"))
    assert (meta["version_no"], meta["operator"], meta["result"], meta["action"]) == (
        24, "uamp-server", "success", "publish",
    )
    assert meta["hash"] == sha256_hex(content)
    assert validated == [content]
    assert (fake.reloads, fake.marks) == (1, 1)
    assert audit_log == [{"action": "publish", "ok": True, "version_no": 24, "hash": sha256_hex(content)}]


def test_first_publish_without_a_live_fragment(
    layout: Layout, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str
) -> None:
    result = publish(content)
    assert layout.fragment.read_text(encoding="utf-8") == content
    assert result["steps"][1] == {"step": "backup", "ok": True, "ms": None, "file": None}
    assert history_files("*-replaced-*") == []
    assert len(history_files("*-published-*.conf")) == 1


def test_rollback_runs_the_same_flow_and_is_recorded_as_rollback(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str
) -> None:
    result = publisher.rollback(content, 7, "uamp-server", sha256_hex(content))
    assert [(step["step"], step["ok"]) for step in result["steps"]] == HAPPY_STEPS
    assert result["version_no"] == 7 and result["rolled_back"] is False
    assert live.read_text(encoding="utf-8") == content
    [meta_name] = history_files("*.json")
    meta = json.loads((history.history_dir() / meta_name).read_text(encoding="utf-8"))
    assert (meta["action"], meta["version_no"]) == ("rollback", 7)
    assert audit_log[-1]["action"] == "rollback" and audit_log[-1]["ok"] is True


def test_history_write_failure_does_not_turn_a_live_publish_into_a_failure(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str,
    monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(*args: Any, **kwargs: Any) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(publisher.history, "save_published", failing)
    result = publish(content)
    assert result["rolled_back"] is False
    assert live.read_text(encoding="utf-8") == content             # 发布已经生效，就如实报告成功
    assert audit_log[-1]["ok"] is True


# ---------- 触碰线上文件之前就失败 ----------


def test_content_guard_failure_stops_before_staging(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog
) -> None:
    bad = block(access_log=access_log_line(settings.ERROR_LOG), extra=("include /etc/passwd;",))
    with pytest.raises(errors.ContentError) as info:
        publish(bad)
    assert info.value.code == "FORBIDDEN_DIRECTIVE"
    assert validated == []
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert fake.reloads == 0


def test_content_hash_mismatch_is_rejected_before_anything_else(
    live: Path, fake: FakeNginx, validated: list[str], content: str
) -> None:
    with pytest.raises(errors.BadRequest) as info:
        publisher.publish(content, 24, "uamp-server", "0" * 64)
    assert info.value.status == 422
    assert validated == [] and live.read_text(encoding="utf-8") == OLD_FRAGMENT


def test_staging_failure_leaves_the_live_file_untouched(
    live: Path, fake: FakeNginx, audit_log: AuditLog, content: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(fragment: str) -> None:
        raise errors.ValidationError('nginx: [emerg] unknown directive "x" in /etc/nginx/uamp/uamp.conf:3')

    monkeypatch.setattr(publisher.staging, "validate", failing)
    with pytest.raises(errors.ValidationError) as info:
        publish(content)
    assert info.value.status == 422
    assert '[emerg] unknown directive "x"' in info.value.detail
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert history_files("*") == []                                 # 没有新增历史
    assert fake.reloads == 0
    assert audit_log == []                                          # 失败由接口层记审计


def test_backup_failure_stops_before_touching_the_live_file(
    live: Path, fake: FakeNginx, validated: list[str], content: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def failing(live_path: Path) -> None:
        raise OSError("state dir read-only")

    monkeypatch.setattr(publisher.history, "save_replaced", failing)
    with pytest.raises(OSError):
        publish(content)
    assert validated == [content]
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert fake.reloads == 0


def test_nginx_not_running_touches_nothing(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str
) -> None:
    fake.running = False
    with pytest.raises(errors.NginxError) as info:
        publish(content)
    assert (info.value.code, info.value.status) == ("NGINX_NOT_RUNNING", 503)
    assert validated == [] and fake.reloads == 0
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert history_files("*") == []


def test_lock_busy(live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str) -> None:
    with locking.file_lock(settings.STATE_DIR / "publish.lock"), pytest.raises(errors.LockedError) as info:
        publish(content)                                              # 同一时刻只允许一个发布
    assert (info.value.code, info.value.status) == ("LOCKED", 409)
    assert validated == []
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT


def test_publish_takes_the_same_lock_as_reload(live: Path, fake: FakeNginx, validated: list[str], content: str) -> None:
    with locking.file_lock(settings.STATE_DIR / "publish.lock"):
        with pytest.raises(errors.LockedError):
            publish(content)
        with pytest.raises(errors.LockedError):
            publisher.reload_config()


# ---------- 替换之后失败：自动回滚 ----------


def test_install_hash_mismatch_restores_the_backup_immediately(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str,
    monkeypatch: pytest.MonkeyPatch
) -> None:
    def corrupting_write(path: Path, _data: bytes) -> None:
        path.write_bytes(b"corrupted")                             # 落盘的内容与要发布的内容不一致

    monkeypatch.setattr(publisher, "atomic_write", corrupting_write)
    with pytest.raises(errors.PublishError) as info:
        publish(content)
    assert info.value.code == "INSTALL_MISMATCH"
    assert (info.value.wire_code, info.value.status) == ("PUBLISH_FAILED_ROLLED_BACK", 500)
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert (fake.reloads, fake.snapshots) == (0, 0)                 # 未执行重载
    assert history_files("*-published-*") == []
    [entry] = audit_log
    assert (entry["ok"], entry["rolled_back"], entry["code"]) == (False, True, "INSTALL_MISMATCH")
    assert entry["error"].startswith("替换后回读哈希不一致")


def test_failed_reload_verification_restores_the_backup_and_reloads(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str
) -> None:
    fake.problems = ['nginx: [emerg] unknown directive "x" in /etc/nginx/uamp/uamp.conf:12']
    with pytest.raises(errors.PublishError) as info:
        publish(content)
    assert (info.value.code, info.value.status) == ("PUBLISH_FAILED_ROLLED_BACK", 500)
    assert '[emerg] unknown directive "x"' in info.value.detail
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT          # 线上片段恢复为上一版本
    assert fake.reloads == 2                                          # 回滚后的再次重载
    assert fake.snapshots == 2
    assert fake.marks == 0
    assert history_files("*-published-*") == []                       # 没有记录为新版本
    assert len(history_files("*-replaced-*.conf")) == 1
    [entry] = audit_log
    assert (entry["action"], entry["ok"], entry["rolled_back"], entry["code"]) == (
        "publish", False, True, "PUBLISH_FAILED_ROLLED_BACK",
    )
    assert "[emerg]" in entry["error"]
    assert [step["ok"] for step in entry["steps"]] == [True, True, True, True, False]


def test_rollback_whose_reload_fails_again_raises_rollback_failed(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str
) -> None:
    fake.problems = ["nginx: [emerg] the new config", "nginx: [emerg] the old config"]
    with pytest.raises(errors.PublishError) as info:
        publish(content)
    assert (info.value.code, info.value.status) == ("PUBLISH_FAILED_ROLLBACK_FAILED", 500)
    assert "the old config" in info.value.detail
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT          # 备份已恢复，只是重载仍未通过
    assert fake.reloads == 2
    [entry] = audit_log
    assert (entry["ok"], entry["rolled_back"], entry["code"]) == (False, False, "PUBLISH_FAILED_ROLLBACK_FAILED")


def test_restore_failure_raises_rollback_failed(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str,
    monkeypatch: pytest.MonkeyPatch
) -> None:
    fake.problems = ["nginx: [emerg] bad"]
    monkeypatch.setattr(publisher.history, "restore", raising(OSError("no space left")))
    with pytest.raises(errors.PublishError) as info:
        publish(content)
    assert info.value.code == "PUBLISH_FAILED_ROLLBACK_FAILED"
    assert live.read_text(encoding="utf-8") == content               # 没能恢复：现场保留，等待人工介入
    assert fake.reloads == 1                                         # 恢复失败就不再重载
    [entry] = audit_log
    assert entry["rolled_back"] is False


def test_nginx_gone_before_reload_restores_the_file_and_reports_not_running(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str
) -> None:
    fake.fail_reload = True
    with pytest.raises(errors.PublishError) as info:
        publish(content)
    assert (info.value.code, info.value.status) == ("NGINX_NOT_RUNNING", 503)
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert fake.reloads == 2                                         # 第一次重载失败，回滚时又试了一次
    [entry] = audit_log
    assert entry["rolled_back"] is True


def test_snapshot_failure_still_rolls_back(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    snapshots: list[int] = []

    def flaky() -> object:
        snapshots.append(1)
        if len(snapshots) == 1:                                     # 取现场时 nginx 恰好不在了
            raise errors.NginxError("fake: nginx is not running")
        return object()

    monkeypatch.setattr(fake, "snapshot", flaky)
    with pytest.raises(errors.PublishError) as info:
        publish(content)
    assert info.value.code == "PUBLISH_FAILED_ROLLED_BACK"           # nginx 回来之后回滚成功
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert fake.reloads == 1                                         # 只有回滚时的那一次
    assert len(snapshots) == 2
    assert audit_log[-1]["rolled_back"] is True


def test_unexpected_error_during_verification_still_rolls_back(
    live: Path, fake: FakeNginx, validated: list[str], audit_log: AuditLog, content: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[object] = []

    def flaky(before: object) -> str | None:
        calls.append(before)
        if len(calls) == 1:
            raise OSError("log unreadable")
        return None

    monkeypatch.setattr(fake, "verify_reload", flaky)
    with pytest.raises(errors.PublishError) as info:
        publish(content)
    assert info.value.code == "PUBLISH_FAILED_ROLLED_BACK"
    assert "OSError" in info.value.detail                             # 只报类型，不带内部细节
    assert live.read_text(encoding="utf-8") == OLD_FRAGMENT
    assert fake.reloads == 2
    assert audit_log[-1]["origin"] == "INTERNAL_ERROR" and audit_log[-1]["rolled_back"] is True


# ---------- 校验、重载、重开日志 ----------


def test_validate_runs_both_checks_and_touches_nothing(validated: list[str], content: str) -> None:
    publisher.validate(content)
    assert validated == [content]


def test_validate_rejects_unsafe_content(validated: list[str]) -> None:
    with pytest.raises(errors.ContentError):
        publisher.validate(block(extra=("include /etc/passwd;",)))
    assert validated == []


def test_reload_config_success(fake: FakeNginx, audit_log: AuditLog) -> None:
    result = publisher.reload_config()
    assert result["reloaded"] is True
    assert [(step["step"], step["ok"]) for step in result["steps"]] == [("reload", True), ("verify", True)]
    assert (fake.reloads, fake.marks) == (1, 1)
    assert audit_log == [{"action": "reload", "ok": True}]


def test_reload_config_failure_needs_manual_intervention(fake: FakeNginx, audit_log: AuditLog) -> None:
    fake.problems = ["nginx: [emerg] bad"]
    with pytest.raises(errors.PublishError) as info:
        publisher.reload_config()
    assert (info.value.code, info.value.status) == ("PUBLISH_FAILED_ROLLBACK_FAILED", 500)
    assert "emerg" in info.value.detail
    assert fake.marks == 0
    [entry] = audit_log
    assert (entry["action"], entry["ok"], entry["rolled_back"]) == ("reload", False, False)


def test_reload_config_when_nginx_is_not_running(fake: FakeNginx, audit_log: AuditLog) -> None:
    fake.running = False
    with pytest.raises(errors.NginxError) as info:
        publisher.reload_config()
    assert info.value.code == "NGINX_NOT_RUNNING"
    assert audit_log == []


def test_reopen_logs_sends_usr1(fake: FakeNginx, audit_log: AuditLog) -> None:
    assert publisher.reopen_logs() == {"reopened": True}
    assert (fake.reopens, fake.reloads) == (1, 0)
    assert audit_log == [{"action": "reopen-logs", "ok": True}]
