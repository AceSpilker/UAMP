"""发布编排：校验 → 备份 → 原子替换 → 重载 → 验证 → 失败回滚。

回滚由 Django 发起，内容取自请求体，走的是同一个流程（校验 → 备份 → 替换 → 重载 → 验证 → 失败恢复）。
因此回滚本身也是安全的：回滚内容有问题时，线上配置保持不变。
"""

import logging
import time
from pathlib import Path
from typing import Any

from . import audit, content_guard, history, nginx, settings, staging
from .errors import BadRequest, PublishError
from .fsutil import atomic_write, sha256_hex
from .locking import file_lock

logger = logging.getLogger("uamp.agent")

LOCK_NAME = "publish.lock"
CRITICAL = "PUBLISH_FAILED_ROLLBACK_FAILED"      # 回滚也失败：磁盘与运行中的配置不一致，必须人工介入


def _elapsed(started: float) -> int:
    return int((time.monotonic() - started) * 1000)


def _step(name: str, ok: bool, ms: int | None = None, file: str | None = None) -> dict[str, Any]:
    return {"step": name, "ok": ok, "ms": ms, "file": file}


def _audit_failed(action: str, code: str, reason: str, **fields: Any) -> None:
    """失败的审计记录。回滚也失败是最高级别：审计里带 severity，容器日志按 CRITICAL 记。"""
    if code == CRITICAL:
        logger.critical("%s 失败且未能恢复，需要人工介入: %s", action, reason)
        fields["severity"] = "critical"
    audit.log(action, ok=False, code=code, error=reason, **fields)


def publish(
    content: str, version_no: int, operator: str, content_hash: str | None = None
) -> dict[str, Any]:
    return _apply("publish", content, version_no, operator, content_hash)


def rollback(
    content: str, version_no: int, operator: str, content_hash: str | None = None
) -> dict[str, Any]:
    return _apply("rollback", content, version_no, operator, content_hash)


def validate(content: str) -> None:
    """只校验，不触碰线上文件：内容安全校验 → 暂存校验。"""
    content_guard.check(content)
    staging.validate(content)


def reload_config() -> dict[str, Any]:
    """重载当前配置：SIGHUP → 验证。不改动任何文件，所以验证失败时没有备份可恢复。"""
    with file_lock(settings.STATE_DIR / LOCK_NAME):
        before = nginx.snapshot()
        started = time.monotonic()
        nginx.reload()
        steps = [_step("reload", True, _elapsed(started))]
        started = time.monotonic()
        problem = nginx.verify_reload(before)
        steps.append(_step("verify", problem is None, _elapsed(started)))
        if problem:
            # 磁盘上的配置没有被加载：nginx 继续按最后一次成功加载的配置运行，两者不一致，需要人工介入
            _audit_failed("reload", CRITICAL, problem, rolled_back=False)
            raise PublishError(
                CRITICAL,
                f"重载验证失败：{problem}。磁盘上的配置没有被加载，需要人工介入",
            )
        nginx.mark_reloaded()
        audit.log("reload", ok=True)
        return {"reloaded": True, "steps": steps}


def reopen_logs() -> dict[str, Any]:
    nginx.reopen_logs()
    audit.log("reopen-logs", ok=True)
    return {"reopened": True}


def _apply(
    action: str, content: str, version_no: int, operator: str, content_hash: str | None
) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    content_guard.check(content)                                    # ① 大小、控制字符、指令白名单、目标网段
    data = content.encode("utf-8")
    digest = sha256_hex(data)
    if content_hash is not None and content_hash != digest:
        raise BadRequest("content_hash 与 content 不符")
    live = settings.FRAGMENT_PATH
    with file_lock(settings.STATE_DIR / LOCK_NAME):                 # 同一时刻只允许一个发布或回滚
        nginx.master_pid()                                          # nginx 不在运行时不触碰线上文件
        started = time.monotonic()
        staging.validate(content)                                   # ② 不通过则直接抛出，线上文件未被触碰
        steps.append(_step("validate", True, _elapsed(started)))
        backup = history.save_replaced(live)                        # ③ 备份不了就不往下走
        steps.append(_step("backup", True, file=backup.name if backup else None))

        started = time.monotonic()
        installed: str | None
        problem = "替换后回读哈希不一致"
        try:
            atomic_write(live, data)                                # ④ 写临时文件 → fsync → 改名 → fsync 目录
            installed = sha256_hex(live.read_bytes())
        except OSError as exc:
            logger.exception("替换片段文件失败")
            installed, problem = None, f"写入片段文件失败（{type(exc).__name__}）"
        steps.append(_step("install", installed == digest, _elapsed(started)))
        if installed != digest:
            raise _recover(action, backup, steps, "INSTALL_MISMATCH", problem, reload=False)

        started = time.monotonic()
        try:
            before = nginx.snapshot()                               # master、worker 列表、error.log 偏移
            nginx.reload()                                          # ⑤
            steps.append(_step("reload", True, _elapsed(started)))
            started = time.monotonic()
            problem = nginx.verify_reload(before)                   # ⑥
            steps.append(_step("verify", problem is None, _elapsed(started)))
        except nginx.NginxError as exc:
            steps.append(_step("reload", False, _elapsed(started)))
            raise _recover(action, backup, steps, exc.code, exc.detail, reload=True) from exc
        except Exception as exc:                                    # 任何意外都要先回滚再上报
            logger.exception("重载阶段发生内部错误")
            steps.append(_step("reload", False, _elapsed(started)))
            raise _recover(
                action, backup, steps, "INTERNAL_ERROR", f"重载阶段发生内部错误（{type(exc).__name__}）", reload=True
            ) from exc
        if problem:
            raise _recover(action, backup, steps, "RELOAD_REJECTED", problem, reload=True)

        # 走到这里发布已经生效：后面只是记录，记不下来不能把结果变成失败
        try:
            history.save_published(content, version_no, operator, action=action)
            nginx.mark_reloaded()
        except Exception:                                           # 只是记录：发布已经生效
            logger.exception("发布已生效，但写历史或重载记录失败")
        audit.log(action, ok=True, version_no=version_no, hash=digest)
        return {"version_no": version_no, "content_hash": digest, "rolled_back": False, "steps": steps}


def _recover(
    action: str,
    backup: Path | None,
    steps: list[dict[str, Any]],
    origin: str,
    reason: str,
    *,
    reload: bool,
) -> PublishError:
    """失败后的自动回滚：恢复备份 →（已经发过重载信号时）再次重载并验证。

    返回应当抛给调用方的异常，审计已经写好。origin 说明失败发生在哪一步（只进审计），code 才是对外的错误码。
    """
    try:
        history.restore(backup, settings.FRAGMENT_PATH)
    except OSError as exc:
        logger.exception("恢复上一版本失败")
        return _failed(
            action, CRITICAL, steps, origin,
            f"{reason}；恢复上一版本失败（{type(exc).__name__}）", rolled_back=False,
        )
    if not reload:
        return _failed(action, origin, steps, origin, f"{reason}，已恢复上一版本，未执行重载", rolled_back=True)
    try:
        nginx.reload()
        remaining = nginx.verify_reload(nginx.snapshot())
    except nginx.NginxError:
        return _failed(
            action, "NGINX_NOT_RUNNING", steps, origin,
            f"{reason}，已恢复上一版本；但 Nginx 未在运行，未能重载", rolled_back=True,
        )
    except Exception as exc:
        logger.exception("恢复上一版本后的重载发生内部错误")
        return _failed(
            action, CRITICAL, steps, origin,
            f"{reason}；恢复上一版本后重载时发生内部错误（{type(exc).__name__}）", rolled_back=False,
        )
    if remaining:
        return _failed(
            action, CRITICAL, steps, origin,
            f"{reason}；恢复上一版本后重载仍然失败：{remaining}", rolled_back=False,
        )
    return _failed(action, "PUBLISH_FAILED_ROLLED_BACK", steps, origin, reason, rolled_back=True)


def _failed(
    action: str, code: str, steps: list[dict[str, Any]], origin: str, reason: str, *, rolled_back: bool
) -> PublishError:
    _audit_failed(action, code, reason, rolled_back=rolled_back, origin=origin, steps=steps)
    return PublishError(code, reason)
