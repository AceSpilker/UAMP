"""授权码管理：生成、自定义、编辑、启停、延期、重新签发、强制下线、授权分配。

规则（设计文档"授权码管理"）：
- 明文只在生成、重新签发的响应里返回一次，库里只有摘要与掩码；
- 摘要冲突：系统生成时自动重试，自定义时提示"已被使用"（已逻辑删除的授权码也算占用）；
- 禁用、提前失效、重新签发、删除都会结束该授权码的全部在线会话；
- 任何变更之后授权范围缓存立即失效，在线用户的下一次请求即按新状态判断。

应用模块的服务（apps_by_ids）在函数内部延迟导入。
"""
from __future__ import annotations

import datetime

from django.db import IntegrityError, transaction

from apps.permission.services.access import (
    online_session_count,
    online_session_counts,
    revoke_code_sessions,
    revoke_session,
    revoke_sessions_past,
    sessions_by_ids,
)
from apps.permission.services.session import (
    REASON_CODE_DELETED,
    REASON_CODE_DISABLED,
    REASON_CODE_EXPIRED,
    REASON_CODE_REISSUED,
    REASON_REVOKED_BY_ADMIN,
)
from apps.system.services import get_config
from common.context import get_admin_id
from common.exceptions.errors import (
    CODE_TAKEN,
    CUSTOM_CODE_DISABLED,
    CUSTOM_CODE_INVALID,
    DATA_CONFLICT,
    NOT_FOUND,
    BizError,
    param_error,
)
from common.utils.time import now

from ..models import (
    KIND_CUSTOM,
    KIND_GENERATED,
    STATUS_ACTIVE,
    STATUS_DISABLED,
    STATUS_PENDING,
    AuthCode,
    AuthCodeApplication,
)
from .authz import (
    STATUS_EXHAUSTED,
    STATUS_EXPIRED,
    effective_status,
    invalidate_authz_cache,
    invalidate_authz_caches,
)
from .code import (
    BODY_LENGTH,
    code_hint,
    custom_problem,
    generate,
    hash_code,
    normalize,
    valid_prefix,
    validate_custom,
)

MAX_BATCH = 100                                   # 一次最多生成 100 个
MAX_DURATION_MINUTES = 10 * 525600               # 会话时长的绝对上限（10 年），防止离谱的取值让时间溢出
EDIT_FIELDS = (
    "name", "remark", "start_at", "expire_at", "max_usage", "max_concurrent_sessions", "session_duration_minutes",
)


# ------------------------------------------------------------------ 默认值与校验
def default_prefix() -> str:
    """系统参数 authcode.prefix（默认 UAMP）。参数被改得不合法时直接报字段错误，不生成验证不了的授权码。"""
    prefix = normalize(get_config("authcode.prefix", "UAMP") or "UAMP")
    if not valid_prefix(prefix):
        raise param_error("prefix", "默认前缀须为 1 到 8 位大写字母或数字（系统参数 authcode.prefix）")
    return prefix


def default_duration() -> int:
    """新建授权码时会话时长的默认值：系统参数 session.default_duration_minutes，并限制在当前允许的最大值之内。"""
    try:
        default = int(get_config("session.default_duration_minutes", 10080))
        maximum = int(get_config("session.max_duration_minutes", 525600))
    except (TypeError, ValueError):
        return 10080
    return max(1, min(default, maximum, MAX_DURATION_MINUTES))


def max_duration() -> int:
    """当前允许的最大会话时长（分钟）。"""
    try:
        maximum = int(get_config("session.max_duration_minutes", 525600))
    except (TypeError, ValueError):
        maximum = 525600
    return max(1, min(maximum, MAX_DURATION_MINUTES))


def check_app_ids(app_ids) -> list[int]:
    """去重并确认应用都存在。已停用的应用也可以授权：重新启用后授权自动恢复，不需要再配一遍。"""
    wanted = list(dict.fromkeys(int(app_id) for app_id in app_ids or ()))
    if not wanted:
        return []
    from apps.application.services import apps_by_ids

    found = apps_by_ids(set(wanted))
    missing = [app_id for app_id in wanted if app_id not in found]
    if missing:
        raise param_error("app_ids", "应用不存在：" + "、".join(str(app_id) for app_id in missing))
    return wanted


def _hash_taken(code_hash: str, *, exclude_id: int | None = None) -> bool:
    """摘要是否已被占用：已逻辑删除的授权码也算占用。"""
    queryset = AuthCode.all_objects.filter(code_hash=code_hash)
    if exclude_id is not None:
        queryset = queryset.exclude(pk=exclude_id)
    return queryset.exists()


def _new_generated_code(prefix: str, taken: set[str], *, exclude_id: int | None = None) -> str:
    """生成一个摘要未被占用的授权码。摘要冲突（概率可忽略）时换一个再来，最终由唯一索引兜底。"""
    for _ in range(20):
        candidate = generate(prefix)
        digest = hash_code(candidate)
        if digest in taken:
            continue
        if not _hash_taken(digest, exclude_id=exclude_id):
            taken.add(digest)
            return candidate
    raise BizError(DATA_CONFLICT, detail="无法生成不重复的授权码，请重试")


def check_custom(raw: str, *, exclude_id: int | None = None) -> str:
    """录入自定义授权码前的三道检查：开关 → 规则 → 唯一。返回规范化后的授权码。"""
    if not get_config("authcode.custom_enabled", True):
        raise BizError(CUSTOM_CODE_DISABLED)
    try:
        code = validate_custom(raw or "")
    except BizError as exc:
        raise BizError(CUSTOM_CODE_INVALID, detail=custom_problem(raw or "")) from exc
    if _hash_taken(hash_code(code), exclude_id=exclude_id):
        raise BizError(CODE_TAKEN)
    return code


def _link_apps(codes: list[AuthCode], app_ids: list[int]) -> None:
    if not app_ids:
        return
    operator = get_admin_id()
    AuthCodeApplication.objects.bulk_create(
        [
            AuthCodeApplication(code=code, application_id=app_id, created_by=operator, updated_by=operator)
            for code in codes
            for app_id in app_ids
        ]
    )


# ------------------------------------------------------------------ 生成
def create_codes(payload: dict) -> list[tuple[AuthCode, str]]:
    """生成一批授权码（kind=generated，最多 100 个）或录入一个自定义授权码（kind=custom）。

    返回 [(授权码记录, 明文)]：同一批共用名称与同一套参数，明文只在这里返回一次。初始状态为待启用，
    enable_now 为真时直接启用；app_ids 在创建之后分配。
    """
    kind = payload.get("kind") or "generated"
    custom = kind == "custom"
    count = int(payload.get("count") or 1)
    if custom:
        plaintexts = [check_custom(payload.get("code") or "")]
        prefix = ""
    else:
        prefix = normalize(payload.get("prefix") or "") or default_prefix()
        plaintexts = _generate_batch(prefix, count)
    app_ids = check_app_ids(payload.get("app_ids"))
    fields = {
        "name": payload["name"],
        "remark": payload.get("remark") or "",
        "status": STATUS_ACTIVE if payload.get("enable_now") else STATUS_PENDING,
        "start_at": payload.get("start_at"),
        "expire_at": payload.get("expire_at"),
        "max_usage": int(payload.get("max_usage") or 0),
        "max_concurrent_sessions": int(payload.get("max_concurrent_sessions") or 0),
        "session_duration_minutes": int(payload.get("session_duration_minutes") or default_duration()),
    }

    for _attempt in range(5):
        try:
            with transaction.atomic():
                created: list[AuthCode] = []
                for plaintext in plaintexts:
                    code = AuthCode(
                        code_hash=hash_code(plaintext),
                        code_kind=KIND_CUSTOM if custom else KIND_GENERATED,
                        code_hint=code_hint(plaintext, kind),
                        prefix=None if custom else plaintext[:-BODY_LENGTH],
                        **fields,
                    )
                    code.save()
                    created.append(code)
                _link_apps(created, app_ids)
            return list(zip(created, plaintexts, strict=True))
        except IntegrityError:
            if custom:
                raise BizError(CODE_TAKEN) from None       # 并发录入了同一个值：由唯一索引兜底
            plaintexts = _generate_batch(prefix, count)    # 摘要冲突（概率可忽略）：整批重新生成
    raise BizError(DATA_CONFLICT, detail="生成的授权码摘要冲突，请重试")


def _generate_batch(prefix: str, count: int) -> list[str]:
    taken: set[str] = set()
    return [_new_generated_code(prefix, taken) for _ in range(count)]


# ------------------------------------------------------------------ 编辑、删除、启停、延期
def _end_sessions_after_shortening(code: AuthCode) -> int:
    """授权码的结束时间被改早之后：已经过期的，全部在线会话随之失效；否则结束过期时间晚于新结束时间的会话。"""
    if code.expire_at is None:
        return 0
    if code.expire_at <= now():
        return revoke_code_sessions(code.pk, REASON_CODE_EXPIRED)
    return revoke_sessions_past(code.pk, code.expire_at, REASON_CODE_EXPIRED)


def update_code(code: AuthCode, payload: dict) -> AuthCode:
    """编辑名称、备注、有效期、使用次数上限、并发上限、会话时长。

    只写这些列，不覆盖验证时自增的 usage_count；调小会话时长只影响之后建立的会话。
    """
    for field in EDIT_FIELDS:
        setattr(code, field, payload[field])
    with transaction.atomic():
        code.save(update_fields=list(EDIT_FIELDS))
        _end_sessions_after_shortening(code)
    invalidate_authz_cache(code.pk)
    return code


def delete_code(code: AuthCode) -> None:
    """逻辑删除：先结束全部在线会话，授权关联一并打标记。历史使用记录仍然保留。"""
    with transaction.atomic():
        revoke_code_sessions(code.pk, REASON_CODE_DELETED)
        AuthCodeApplication.objects.filter(code=code).delete()     # 查询集删除 = 批量打删除标记
        code.delete()                                            # 逻辑删除
    invalidate_authz_cache(code.pk)


def enable_code(code: AuthCode) -> AuthCode:
    """启用：仅当未过期、未达使用上限时可用。已经启用的不做任何改动。"""
    if code.status == STATUS_ACTIVE:
        return code
    status = effective_status(code)
    if status == STATUS_EXPIRED:
        raise BizError(DATA_CONFLICT, detail="授权码已过期，请先延期再启用")
    if status == STATUS_EXHAUSTED:
        raise BizError(DATA_CONFLICT, detail="授权码使用次数已达上限，请先调大上限再启用")
    code.status = STATUS_ACTIVE
    code.save(update_fields=["status"])
    invalidate_authz_cache(code.pk)
    return code


def disable_code(code: AuthCode) -> AuthCode:
    """禁用：立即结束全部在线会话。已经禁用的不做任何改动。"""
    if code.status == STATUS_DISABLED:
        return code
    with transaction.atomic():
        code.status = STATUS_DISABLED
        code.save(update_fields=["status"])
        revoke_code_sessions(code.pk, REASON_CODE_DISABLED)
    invalidate_authz_cache(code.pk)
    return code


def extend_code(code: AuthCode, expire_at: datetime.datetime | None) -> AuthCode:
    """调整结束时间：空 = 永久有效；早于当前时间 = 提前失效（结束全部会话）。授权码的状态不变。"""
    current = now()
    if expire_at is not None and expire_at > current and code.start_at is not None and expire_at < code.start_at:
        raise param_error("expire_at", "结束时间不能早于生效时间")
    with transaction.atomic():
        code.expire_at = expire_at
        code.save(update_fields=["expire_at"])
        _end_sessions_after_shortening(code)
    invalidate_authz_cache(code.pk)
    return code


# ------------------------------------------------------------------ 重新签发
def _reissue_plaintext(code: AuthCode, kind: str, custom_code: str | None, taken: set[str]) -> str:
    """重新签发用的新明文：系统生成时沿用这个授权码原来的前缀；自定义时要过自定义的全部检查。

    taken 是同一批里已经用掉的摘要，保证一批之内不会生成两个相同的授权码。
    """
    if kind == "custom":
        plaintext = check_custom(custom_code or "", exclude_id=code.pk)
        taken.add(hash_code(plaintext))
        return plaintext
    prefix = code.prefix if code.code_kind == KIND_GENERATED and code.prefix and valid_prefix(code.prefix) else ""
    return _new_generated_code(prefix or default_prefix(), taken, exclude_id=code.pk)


def _replace_plaintext(code: AuthCode, plaintext: str, kind: str) -> None:
    """换掉摘要与掩码，并结束全部在线会话（旧明文若已泄露也随之作废）。必须在事务内调用。"""
    code.code_hash = hash_code(plaintext)
    code.code_hint = code_hint(plaintext, kind)
    code.code_kind = KIND_CUSTOM if kind == "custom" else KIND_GENERATED
    code.prefix = None if kind == "custom" else plaintext[:-BODY_LENGTH]
    try:
        code.save(update_fields=["code_hash", "code_hint", "code_kind", "prefix"])
    except IntegrityError as exc:
        raise BizError(CODE_TAKEN) from exc             # 并发录入了同一个值：由唯一索引兜底
    revoke_code_sessions(code.pk, REASON_CODE_REISSUED)


def reissue_code(code: AuthCode, kind: str, custom_code: str | None = None) -> tuple[AuthCode, str]:
    """重新签发：换一个新的授权码明文并替换哈希，其他参数不变。返回 (授权码, 新明文)。"""
    plaintext = _reissue_plaintext(code, kind, custom_code, set())
    with transaction.atomic():
        _replace_plaintext(code, plaintext, kind)
    invalidate_authz_cache(code.pk)                    # 提交之后才让缓存失效
    return code, plaintext


def reissue_codes(code_ids: list[int], kind: str) -> list[tuple[AuthCode, str]]:
    """批量重新签发（结果弹窗里的"重新生成"）：只限系统生成的授权码，整批在同一个事务里替换。"""
    if kind != "generated":
        raise param_error("kind", "批量重新签发只支持系统生成")
    wanted = list(dict.fromkeys(int(code_id) for code_id in code_ids or ()))
    codes = {code.pk: code for code in AuthCode.objects.filter(pk__in=wanted)}
    missing = [code_id for code_id in wanted if code_id not in codes]
    if missing:
        raise BizError(NOT_FOUND)
    custom = [code for code in codes.values() if code.code_kind == KIND_CUSTOM]
    if custom:
        raise BizError(DATA_CONFLICT, detail="只有系统生成的授权码可以批量重新签发")
    taken: set[str] = set()
    result = [(code, _reissue_plaintext(code, kind, None, taken)) for code in codes.values()]
    with transaction.atomic():
        for code, plaintext in result:
            _replace_plaintext(code, plaintext, kind)
    invalidate_authz_caches(code.pk for code, _plain in result)
    return result


# ------------------------------------------------------------------ 强制下线
def revoke_sessions(code: AuthCode, session_id: int | None = None) -> int:
    """强制下线：session_id 为空时下线该授权码的全部在线会话。返回受影响的会话数。"""
    if session_id is None:
        return revoke_code_sessions(code.pk, REASON_REVOKED_BY_ADMIN)
    row = sessions_by_ids([session_id]).get(session_id)
    if row is None or row.code_id != code.pk:
        raise BizError(NOT_FOUND)
    return 1 if revoke_session(session_id, REASON_REVOKED_BY_ADMIN) else 0


# ------------------------------------------------------------------ 授权分配
def _assigned_ids(code: AuthCode) -> set[int]:
    """当前未删除的授权关联对应的应用 id。"""
    rows = AuthCodeApplication.objects.filter(code=code).values_list("application_id", flat=True)
    return {int(app_id) for app_id in rows}


def assigned_apps(code: AuthCode) -> dict:
    """这个授权码当前分配的应用 id（含已停用的，分配页据此回显）与在线会话数。"""
    return {"app_ids": sorted(_assigned_ids(code)), "online_sessions": online_session_count(code.pk)}


def assign_apps(code: AuthCode, app_ids) -> dict:
    """整体替换授权的应用：一个事务内算差集并增删关联记录，提交后授权范围缓存失效。

    返回 {affected_sessions, added, removed}：受影响的在线会话数，以及本次增加与移除的应用编码。
    """
    wanted = check_app_ids(app_ids)
    affected = online_session_count(code.pk)
    with transaction.atomic():
        current = _assigned_ids(code)
        added_ids = [app_id for app_id in wanted if app_id not in current]
        removed_ids = sorted(current - set(wanted))
        if removed_ids:
            # 查询集删除 = 打删除标记；deleted_id 写成本行 id 之后这组组合可以被重新使用
            AuthCodeApplication.objects.filter(code=code, application_id__in=removed_ids).delete()
        if added_ids:
            _link_apps([code], added_ids)
    invalidate_authz_cache(code.pk)

    from apps.application.services import apps_by_ids

    apps = apps_by_ids(set(added_ids) | set(removed_ids))
    return {
        "affected_sessions": affected,
        "added": [apps[app_id].code for app_id in added_ids if app_id in apps],
        "removed": [apps[app_id].code for app_id in removed_ids if app_id in apps],
    }


# ------------------------------------------------------------------ 列表统计
def code_stats(code_ids) -> dict[int, dict]:
    """一批授权码的在线会话数与已授权应用：{code_id: {online_sessions, app_count, apps}}，列表页一次算好。"""
    ids = [int(code_id) for code_id in code_ids or ()]
    stats = {code_id: {"online_sessions": 0, "app_count": 0, "apps": []} for code_id in ids}
    if not ids:
        return stats
    for code_id, total in online_session_counts(ids).items():
        stats[code_id]["online_sessions"] = int(total)

    links: dict[int, list[int]] = {}
    rows = AuthCodeApplication.objects.filter(code_id__in=ids).values_list("code_id", "application_id").order_by("id")
    for code_id, app_id in rows:
        links.setdefault(int(code_id), []).append(int(app_id))

    from apps.application.services import apps_by_ids

    apps = apps_by_ids({app_id for values in links.values() for app_id in values})
    for code_id, app_ids in links.items():
        items = [
            {"id": app_id, "code": apps[app_id].code, "name": apps[app_id].name}
            for app_id in app_ids
            if app_id in apps
        ]
        stats[code_id].update(app_count=len(items), apps=items)
    return stats


__all__ = [
    "MAX_BATCH",
    "MAX_DURATION_MINUTES",
    "assign_apps",
    "assigned_apps",
    "check_app_ids",
    "check_custom",
    "code_stats",
    "create_codes",
    "default_duration",
    "default_prefix",
    "delete_code",
    "disable_code",
    "enable_code",
    "extend_code",
    "max_duration",
    "reissue_code",
    "reissue_codes",
    "revoke_sessions",
    "update_code",
]
