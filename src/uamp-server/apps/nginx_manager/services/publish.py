"""发布与回滚的编排。

发布：发布锁 → 规则指纹比对 → 冲突必须为 0 → 整体自检 → 分配版本号 → Agent 发布
（暂存校验 → 备份 → 原子替换 → 重载 → 验证，失败自动回滚）→ 记录成功版本、规则置为已发布
→ 后端经 Nginx 探测 /healthz → 不通过时回滚到上一版本。
回滚：同一把锁、同一套流程，内容取自数据库里的目标版本；新增一条"回滚"记录并置为当前。

两层互斥：这里的 Redis 发布锁（120 秒）与 Agent 侧的文件锁，保证不会出现并发发布。
发布在请求内同步完成（通常 1–2 秒），不引入异步任务与轮询。
"""
from __future__ import annotations

import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager

import httpx
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.proxy.services import (
    assert_safe,
    build_fragment,
    conflict_error,
    mark_rules_published,
    rules_hash,
    sync_conflict_status,
    sync_rule_status,
    upstream_allowlists,
)
from common import cache
from common.cache import Keys

# 平台错误码。30012 的常量与 Agent 的错误码同名，这里换个名字，免得和 Agent 的字符串混用
from common.exceptions.errors import (
    DATA_CONFLICT,
    NGINX_SYNTAX,
    NOT_FOUND,
    PUBLISH_BUSY,
    PUBLISH_FAILED_ROLLED_BACK,
    RULES_CHANGED,
    BizError,
    service_unavailable,
)
from common.exceptions.errors import ROLLBACK_FAILED as ROLLBACK_FAILED_CODE
from common.logging import log_event
from common.utils.logmeta import set_log_meta

from ..exceptions import ROLLBACK_FAILED, ROLLED_BACK, AgentError
from ..models import (
    STATUS_FAILED,
    STATUS_ROLLED_BACK,
    STATUS_SUCCESS,
    TRIGGER_MANUAL,
    TRIGGER_ROLLBACK,
    ConfigHistory,
)
from .agent_client import AgentClient, agent_steps, content_hash, get_client, translate
from .history import (
    create_record,
    current_version,
    failure_message,
    get_history,
    next_version_no,
    result_data,
    set_current,
)

logger = logging.getLogger("uamp.nginx")

LOCK_TTL = 120                   # 发布锁的过期时间：持锁方崩溃后锁会自己释放
PROBE_TIMEOUT = 5.0
PROBE_PATH = "/healthz"
AGENT_UNREACHABLE_CODE = "AGENT_UNREACHABLE"
# 发布后探测开关。测试与本地联调（平台入口前面没有 Nginx）关掉；生产环境必须开着。
ENTRY_PROBE = True


# ------------------------------------------------------------------ 公共部分
@contextmanager
def publish_lock() -> Iterator[None]:
    """Redis 发布锁。拿不到说明已有发布或回滚在执行（30008）；Redis 不可用时无法互斥，拒绝执行。"""
    try:
        token = cache.acquire_lock(Keys.PUBLISH_LOCK, LOCK_TTL)
    except cache.RedisUnavailable as exc:
        raise service_unavailable("Redis 不可用，无法获取发布锁") from exc
    if token is None:
        raise BizError(PUBLISH_BUSY) from None
    try:
        yield
    finally:
        cache.release_lock(Keys.PUBLISH_LOCK, token)


def _operator(request) -> str:
    """Agent 本机审计里的操作人：管理员的登录名；没有请求（内部调用）时记 uamp-server。"""
    return getattr(getattr(request, "user", None), "username", "") or "uamp-server"


def _log_meta(request, description: str, record: ConfigHistory | None = None) -> None:
    """操作日志的操作对象与说明。失败原因在抛错之前写好，中间件在响应后统一落库。"""
    if request is None:
        return
    meta: dict = {"description": description}
    if record is not None:
        meta.update(target_type="nginx_config", target_id=record.pk)
    set_log_meta(request, **meta)


def _detail(exc: BizError) -> str:
    return str((exc.data or {}).get("detail") or exc.message)


def _elapsed(started: float) -> int:
    return int((time.perf_counter() - started) * 1000)


def _level(code: str) -> int:
    """回滚也失败属于最高级别告警，其余失败记 WARNING 以上。"""
    return logging.CRITICAL if code == ROLLBACK_FAILED else logging.WARNING


def _summary(conflicts: list[dict]) -> str:
    return "；".join(dict.fromkeys(item["message"] for item in conflicts))


def _record_agent_failure(*, version_no: int, content: str, digest: str, rules_hash_value: str, rule_count: int,
                          exc: AgentError, duration_ms: int, trigger_type: str,
                          rollback_to_id: int | None = None) -> ConfigHistory:
    """失败的尝试同样占用序号：记一条 failed 的配置历史，带 Agent 的错误码、校验输出与分步结果。"""
    return create_record(
        version_no=version_no, content=content, content_hash=digest, rules_hash=rules_hash_value, rule_count=rule_count,
        status=STATUS_FAILED, is_current=False, trigger_type=trigger_type, rollback_to_id=rollback_to_id,
        validation_output=exc.detail if exc.code == "VALIDATION_FAILED" else None,
        error_message=failure_message(exc.code, exc.detail or exc.message),
        steps=agent_steps(exc), duration_ms=duration_ms,
    )


def _record_unreachable(
    *, version_no: int, content: str, digest: str, rules_hash_value: str, rule_count: int,
    reason: str, duration_ms: int, trigger_type: str, rollback_to_id: int | None = None,
) -> ConfigHistory:
    """Agent 不可达：线上没有任何变化，发布记录标记失败。"""
    return create_record(
        version_no=version_no, content=content, content_hash=digest, rules_hash=rules_hash_value, rule_count=rule_count,
        status=STATUS_FAILED, is_current=False, trigger_type=trigger_type, rollback_to_id=rollback_to_id,
        error_message=failure_message(AGENT_UNREACHABLE_CODE, reason), steps=[], duration_ms=duration_ms,
    )


def _annotate(history: ConfigHistory, message: str, *, status: str | None = None) -> None:
    fields = ["error_message"]
    history.error_message = message
    if status is not None:
        history.status = status
        fields.append("status")
    history.save(update_fields=fields)


def entry_probe() -> str | None:
    """发布后探测：后端经 Nginx 访问平台入口的 /healthz，必须返回 200。通过返回 None，否则返回失败原因。

    Agent 的验证只看 Nginx 自己（error.log 与 worker 更替）；入口整体是否可用要绕到外面再看一眼。
    """
    origin = (getattr(settings, "PLATFORM_ORIGIN", "") or "").strip().rstrip("/")
    if not origin:
        return None
    url = f"{origin}{PROBE_PATH}"
    try:
        with httpx.Client(verify=False, trust_env=False, follow_redirects=False, timeout=PROBE_TIMEOUT) as client:
            response = client.get(url)
    except httpx.HTTPError as exc:
        return f"{url} 无法访问（{type(exc).__name__}）"
    if response.status_code != 200:
        return f"{url} 返回 HTTP {response.status_code}"
    return None


# ------------------------------------------------------------------ 校验
def validate_config(rules_hash_value: str, *, request=None, client: AgentClient | None = None) -> dict:
    """后端整体自检 + Agent 暂存校验。不写发布记录，不触碰线上文件。返回 {valid, output}。"""
    client = client or get_client()
    if rules_hash() != rules_hash_value:
        _log_meta(request, "校验中止：规则在预览之后被修改，需要重新预览")
        raise BizError(RULES_CHANGED) from None
    fragment = build_fragment()                            # 含整体自检（30006）
    try:
        data = client.validate(fragment["content"])
    except AgentError as exc:
        error = translate(exc)
        log_event(logger, logging.WARNING, "Agent 校验失败", agent_code=exc.code, detail=exc.detail)
        _log_meta(request, f"校验失败：{_detail(error)}")
        raise error from exc
    except BizError as exc:
        _log_meta(request, f"校验失败：{_detail(exc)}")
        raise
    output = str(data.get("output") or "")
    if not data.get("valid", True):                # Agent 以 ok = true 报告校验不通过时，同样按 30007 返回
        _log_meta(request, f"校验失败：{output}")
        raise BizError(NGINX_SYNTAX, data={"output": output, "detail": output}) from None
    _log_meta(request, f"校验通过，规则 {fragment['rule_count']} 条")
    return {"valid": True, "output": output}


# ------------------------------------------------------------------ 发布
def publish_config(rules_hash_value: str, *, request=None, client: AgentClient | None = None) -> dict:
    """同步发布。成功返回 PublishResult；失败抛 BizError，码见 nginx_config 一节
    （30003 冲突、30006 安全校验、30007 语法、30008 进行中、30009 规则已变、30010 Agent 不可用、30011 / 30012）。"""
    client = client or get_client()
    operator = _operator(request)
    with publish_lock():
        # ---- 后端预检：不通过时返回明确原因，不调用 Agent
        if rules_hash() != rules_hash_value:
            _log_meta(request, "发布中止：规则在预览之后被修改，需要重新预览")
            raise BizError(RULES_CHANGED) from None
        conflicts = sync_conflict_status()
        if conflicts:
            _log_meta(request, f"发布中止：{_summary(conflicts)}")
            raise conflict_error(conflicts)
        version_no = next_version_no()
        try:
            fragment = build_fragment(version_no=version_no)     # 含整体自检：指令白名单、目标网段（30006）
        except BizError:
            _log_meta(request, f"发布中止：生成的配置没有通过安全校验（v{version_no} 未发布）")
            raise
        if fragment["rules_hash"] != rules_hash_value:           # 生成期间规则又被改了
            _log_meta(request, "发布中止：规则在生成配置时被修改，需要重新预览")
            raise BizError(RULES_CHANGED) from None

        # ---- Agent 发布：暂存校验 → 备份 → 原子替换 → 重载 → 验证（失败自动回滚）
        previous = current_version()
        started = time.perf_counter()
        try:
            data = client.publish(fragment["content"], version_no, operator)
        except AgentError as exc:
            error = translate(exc)
            record = None
            if exc.code != "LOCKED":                 # 被 Agent 拒之门外不算一次尝试
                record = _record_agent_failure(
                    version_no=version_no, content=fragment["content"], digest=fragment["content_hash"],
                    rules_hash_value=fragment["rules_hash"], rule_count=fragment["rule_count"], exc=exc,
                    duration_ms=_elapsed(started), trigger_type=TRIGGER_MANUAL,
                )
            log_event(logger, _level(exc.code), f"发布失败：v{version_no}", version_no=version_no,
                      agent_code=exc.code, detail=exc.detail)
            _log_meta(request, f"发布 v{version_no} 失败：{_detail(error)}", record)
            raise error from exc
        except BizError as exc:                       # Agent 不可达，或响应不是约定的结构
            reason = _detail(exc)
            record = _record_unreachable(
                version_no=version_no, content=fragment["content"], digest=fragment["content_hash"],
                rules_hash_value=fragment["rules_hash"], rule_count=fragment["rule_count"], reason=reason,
                duration_ms=_elapsed(started), trigger_type=TRIGGER_MANUAL,
            )
            log_event(logger, logging.WARNING, f"发布失败：v{version_no}，{reason}", version_no=version_no)
            _log_meta(request, f"发布 v{version_no} 失败：{reason}", record)
            raise
        duration_ms = _elapsed(started)

        # ---- 记录成功版本（与撤下旧的当前版本在同一事务里），规则置为已发布
        with transaction.atomic():
            history = create_record(
                version_no=version_no, content=fragment["content"], content_hash=fragment["content_hash"],
                rules_hash=fragment["rules_hash"], rule_count=fragment["rule_count"], status=STATUS_SUCCESS,
                is_current=False, trigger_type=TRIGGER_MANUAL, steps=data.get("steps") or [],
                duration_ms=duration_ms, published_at=timezone.now(),
            )
            set_current(history, replaced_by_rollback=False)
        mark_rules_published()
        _log_meta(request, f"发布 v{version_no}，规则 {fragment['rule_count']} 条，耗时 {duration_ms} 毫秒", history)
        log_event(logger, logging.INFO, f"发布完成：v{version_no}", version_no=version_no,
                  duration_ms=duration_ms, rule_count=fragment["rule_count"])

        # ---- 发布后探测：经 Nginx 访问 /healthz 必须返回 200，否则回滚到上一版本
        problem = entry_probe() if ENTRY_PROBE else None
        if problem is not None:
            _recover_after_probe_failure(history, previous, problem, client=client, operator=operator, request=request)
        return result_data(history)


def _recover_after_probe_failure(history: ConfigHistory, previous: ConfigHistory | None, problem: str, *,
                                 client: AgentClient, operator: str, request=None) -> None:
    """发布后的探测没有通过：回滚到上一版本。一定抛错（30011 或 30012），所以没有返回值。"""
    detail = f"发布后探测未通过（{problem}）"
    log_event(logger, logging.ERROR, f"发布后探测未通过：v{history.version_no}", version_no=history.version_no,
              detail=problem)
    if previous is None:
        text = f"{detail}；没有可回滚的版本，需人工处理"
        _annotate(history, failure_message(ROLLBACK_FAILED, text))
        _log_meta(request, f"发布 v{history.version_no} {text}", history)
        raise BizError(ROLLBACK_FAILED_CODE, data={"detail": text, "steps": history.steps or []}) from None
    try:
        rolled = _rollback_locked(previous, client=client, operator=operator)
    except BizError as exc:
        text = f"{detail}；自动回滚失败，需人工处理"
        _annotate(history, failure_message(ROLLBACK_FAILED, text))
        _log_meta(request, f"发布 v{history.version_no} {text}", history)
        raise BizError(
            ROLLBACK_FAILED_CODE, data={"detail": text, "steps": (exc.data or {}).get("steps") or []},
        ) from exc
    # 回滚成功：这次发布改记为失败，并注明已恢复上一版本
    text = f"{detail}，已回滚到 v{previous.version_no}"
    _annotate(history, failure_message(ROLLED_BACK, text), status=STATUS_FAILED)
    _log_meta(request, f"发布 v{history.version_no} {text}", history)
    raise BizError(PUBLISH_FAILED_ROLLED_BACK, data={"detail": text, "steps": rolled["steps"]}) from None


# ------------------------------------------------------------------ 回滚
def check_rollback_target(target: ConfigHistory) -> None:
    """只能回滚到成功且非当前的版本。"""
    if target.is_current:
        raise BizError(DATA_CONFLICT, detail=f"v{target.version_no} 就是当前生效版本") from None
    if target.status == STATUS_ROLLED_BACK:
        raise BizError(DATA_CONFLICT, detail=f"v{target.version_no} 已被回滚替代，不能再回滚到它") from None
    if target.status != STATUS_SUCCESS:
        raise BizError(DATA_CONFLICT, detail=f"v{target.version_no} 是一次失败的尝试，不能回滚到它") from None


def _rollback_locked(target: ConfigHistory, *, client: AgentClient, operator: str, request=None) -> dict:
    """把 target 的内容装回线上。调用方必须已经持有发布锁。成功返回 PublishResult，失败抛 BizError。"""
    content = target.content
    digest = content_hash(content)
    try:
        allowlist, _ = upstream_allowlists()
        assert_safe(content, allowlist)          # 白名单可能已被收紧：Django 侧先拦住，不调用 Agent（30006）
    except BizError:
        _log_meta(request, f"回滚到 v{target.version_no} 中止：目标版本的内容没有通过当前的安全校验")
        raise
    version_no = next_version_no()
    started = time.perf_counter()
    try:
        data = client.rollback(content, version_no, operator)
    except AgentError as exc:
        error = translate(exc)
        record = None
        if not exc.is_content_error:
            # 内容问题（Agent 侧校验不通过）线上没有任何变化，不新增版本记录；其余失败照常留痕
            record = _record_agent_failure(
                version_no=version_no, content=content, digest=digest, rules_hash_value=target.rules_hash,
                rule_count=target.rule_count, exc=exc, duration_ms=_elapsed(started), trigger_type=TRIGGER_ROLLBACK,
                rollback_to_id=target.pk,
            )
        log_event(logger, _level(exc.code), f"回滚失败：v{target.version_no} → v{version_no}",
                  version_no=version_no, target=target.version_no, agent_code=exc.code, detail=exc.detail)
        _log_meta(request, f"回滚到 v{target.version_no} 失败：{_detail(error)}", record)
        raise error from exc
    except BizError as exc:
        reason = _detail(exc)
        record = _record_unreachable(
            version_no=version_no, content=content, digest=digest, rules_hash_value=target.rules_hash,
            rule_count=target.rule_count, reason=reason, duration_ms=_elapsed(started), trigger_type=TRIGGER_ROLLBACK,
            rollback_to_id=target.pk,
        )
        log_event(logger, logging.WARNING, f"回滚失败：v{target.version_no}，{reason}", version_no=version_no)
        _log_meta(request, f"回滚到 v{target.version_no} 失败：{reason}", record)
        raise
    duration_ms = _elapsed(started)

    with transaction.atomic():
        history = create_record(
            version_no=version_no, content=content, content_hash=digest, rules_hash=target.rules_hash,
            rule_count=target.rule_count, status=STATUS_SUCCESS, is_current=False, trigger_type=TRIGGER_ROLLBACK,
            steps=data.get("steps") or [], duration_ms=duration_ms, published_at=timezone.now(),
            rollback_to_id=target.pk,
        )
        set_current(history, replaced_by_rollback=True)
    sync_rule_status(content)
    _log_meta(request, f"回滚到 v{target.version_no}（记为 v{version_no}），耗时 {duration_ms} 毫秒", history)
    log_event(logger, logging.INFO, f"回滚完成：v{target.version_no} → v{version_no}", version_no=version_no,
              target=target.version_no, duration_ms=duration_ms)
    return result_data(history)


def rollback_config(version_id: int, *, request=None, client: AgentClient | None = None) -> dict:
    """回滚到指定版本：只能回滚到成功且非当前的版本。返回 PublishResult（rollback_to_id 指向来源版本）。"""
    client = client or get_client()
    operator = _operator(request)
    check_rollback_target(get_history(version_id))
    with publish_lock():
        target = ConfigHistory.objects.filter(pk=version_id).first()     # 拿到锁之后再看一次
        if target is None:
            raise BizError(NOT_FOUND, detail=f"版本记录 #{version_id} 不存在") from None
        check_rollback_target(target)
        return _rollback_locked(target, client=client, operator=operator, request=request)


__all__ = [
    "ENTRY_PROBE",
    "LOCK_TTL",
    "check_rollback_target",
    "entry_probe",
    "publish_config",
    "publish_lock",
    "rollback_config",
    "validate_config",
]
