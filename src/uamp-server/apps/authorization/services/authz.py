"""授权范围与授权码的实时状态。

- 授权范围缓存 uamp:authz:{code_id}：授权码状态、有效期、已授权的应用 id 集合，5 分钟过期兜底；
  授权码或关联关系变更时主动删除，在线用户的下一次请求即按新范围判断；
- "已过期""已达上限"不落库，由有效期与使用次数实时计算；
- 鉴权热路径三层都命中时不访问 MySQL：这里的读取都先走 Redis。

分层约定：本模块只依赖 permission 的会话服务（模块顶层）与自己的模型；permission 对本模块的引用写在函数内部。
"""
from __future__ import annotations

import datetime

from django.db import transaction
from django.db.models import F, Q

from apps.permission.services.access import online_session_counts
from apps.permission.services.session import (
    REASON_CODE_DELETED,
    REASON_CODE_DISABLED,
    REASON_CODE_EXPIRED,
    decode_time,
    encode_time,
)
from common import cache
from common.cache import Keys
from common.exceptions.errors import (
    CODE_DISABLED,
    CODE_EXPIRED,
    CODE_NOT_STARTED,
    CODE_PENDING,
    CODE_USAGE_EXHAUSTED,
    BizError,
)
from common.utils.time import format_dt, now

from ..models import STATUS_ACTIVE, STATUS_DISABLED, STATUS_PENDING, AuthCode, AuthCodeApplication

AUTHZ_TTL = 300                       # 授权范围缓存的过期时间（秒）：删除失败时脏数据最多存在 5 分钟
EXPIRING_DAYS = 7                     # 工作台"7 天内过期"的窗口

# 实时状态（列表的 status 列与筛选取值），顺序即判定顺序
STATUS_EXPIRED = "expired"
STATUS_EXHAUSTED = "exhausted"
STATUS_NOT_STARTED = "not_started"
EFFECTIVE_STATUSES = ("disabled", STATUS_EXPIRED, STATUS_EXHAUSTED, "pending", STATUS_NOT_STARTED, "active")


# ------------------------------------------------------------------ 授权范围缓存
def authz_snapshot(code_id: int) -> dict:
    """授权码的授权范围快照 {exists, status, start_at, expire_at, apps}：先读 Redis，未命中回查数据库并回填。

    授权码已被删除时 exists 为 False（同样缓存 5 分钟）；已删除的授权码不再出现在默认查询集里。
    """
    code_id = int(code_id)
    key = Keys.authz(code_id)
    cached = cache.get(key)
    if isinstance(cached, dict) and "exists" in cached:
        return cached

    row = AuthCode.objects.filter(pk=code_id).values("status", "start_at", "expire_at").first()
    if row is None:
        snapshot = {"exists": False, "status": STATUS_PENDING, "start_at": None, "expire_at": None, "apps": []}
    else:
        app_ids = AuthCodeApplication.objects.filter(code_id=code_id).values_list("application_id", flat=True)
        snapshot = {
            "exists": True,
            "status": row["status"],
            "start_at": encode_time(row["start_at"]),
            "expire_at": encode_time(row["expire_at"]),
            "apps": sorted({int(app_id) for app_id in app_ids}),
        }
    cache.set(key, snapshot, AUTHZ_TTL)
    return snapshot


def invalidate_authz_cache(code_id: int) -> None:
    """授权码或它的授权关系变更之后调用：删除范围缓存，在线用户的下一次请求即按新状态判断。"""
    cache.delete(Keys.authz(int(code_id)))


def invalidate_authz_caches(code_ids) -> None:
    cache.delete(*[Keys.authz(int(code_id)) for code_id in code_ids or ()])


def get_code(code_id: int) -> AuthCode | None:
    """按 id 取未删除的授权码。"""
    return AuthCode.objects.filter(pk=code_id).first()


# ------------------------------------------------------------------ 授权范围
def authorized_app_ids(code) -> set[int]:
    """授权码当前可访问的应用 id 集合：已授权且已启用。code 可以是 id 或授权码记录。

    授权码未启用（待启用 / 已禁用）或已删除时返回空集合。应用是否启用取自"启用应用"缓存，
    应用启停时由应用模块主动失效。
    """
    from apps.application.services import list_active_app_ids  # 其他模块的服务：延迟导入

    code_id = getattr(code, "pk", code)
    snapshot = authz_snapshot(code_id)
    if not snapshot.get("exists") or snapshot.get("status") != STATUS_ACTIVE:
        return set()
    assigned = set(snapshot.get("apps") or ())
    return {app_id for app_id in assigned if app_id in set(list_active_app_ids())}


def remove_app_from_codes(app_id: int) -> None:
    """应用被删除时由应用模块调用：授权关联一并打标记，相关授权码的范围缓存失效。

    不结束会话：在线会话的下一次请求即按新范围判断，返回 403。
    """
    app_id = int(app_id)
    links = AuthCodeApplication.objects.filter(application_id=app_id)
    code_ids = sorted({int(code_id) for code_id in links.values_list("code_id", flat=True)})
    if not code_ids:
        return
    links.delete()                                    # 查询集删除 = 批量打删除标记
    invalidate_authz_caches(code_ids)
    # 调用方通常在事务里调用本函数：提交前删掉的键可能被别的请求用旧数据回填，所以提交之后再删一次
    transaction.on_commit(lambda: invalidate_authz_caches(code_ids))


def app_code_stats(app_id: int) -> dict:
    """某个应用的授权统计（应用删除确认框用）：{code_count, online_sessions}。

    code_count：仍然把这个应用列入授权范围的未删除授权码数；online_sessions：这些授权码当前的在线会话数。
    """
    app_id = int(app_id)
    link_rows = AuthCodeApplication.objects.filter(application_id=app_id).values_list("code_id", flat=True)
    linked_ids = sorted({int(code_id) for code_id in link_rows})
    if not linked_ids:
        return {"code_count": 0, "online_sessions": 0}
    code_ids = list(AuthCode.objects.filter(pk__in=linked_ids).values_list("id", flat=True))
    online = sum(online_session_counts(code_ids).values())
    return {"code_count": len(code_ids), "online_sessions": int(online)}


# ------------------------------------------------------------------ 有效性判定
def code_problem(code: AuthCode) -> int | None:
    """验证时的有效性判定，顺序固定：已禁用 → 待启用 → 未生效 → 已过期 → 使用次数已达上限。有效返回 None。"""
    current = now()
    if code.status == STATUS_DISABLED:
        return CODE_DISABLED
    if code.status == STATUS_PENDING:
        return CODE_PENDING
    if code.start_at is not None and code.start_at > current:
        return CODE_NOT_STARTED
    if code.expire_at is not None and code.expire_at <= current:
        return CODE_EXPIRED
    if code.max_usage and code.usage_count >= code.max_usage:
        return CODE_USAGE_EXHAUSTED
    return None


def problem_error(problem: int, code: AuthCode) -> BizError:
    """把判定结果变成要抛出的业务错误。"尚未生效"附带开始时间，方便用户知道什么时候可以用。"""
    if problem == CODE_NOT_STARTED and code.start_at is not None:
        started_at = format_dt(code.start_at)
        return BizError(
            CODE_NOT_STARTED,
            message=f"授权码尚未生效（开始时间：{started_at}）",
            detail=f"开始时间：{started_at}",
        )
    return BizError(problem)


def session_problem(snapshot: dict) -> str | None:
    """已建立的会话是否随授权码失效：只看状态与有效期（数据来自授权范围快照）。

    使用次数达到上限、尚未到开始时间都只拒绝新的验证，已建立的会话保留。
    """
    if not snapshot.get("exists"):
        return REASON_CODE_DELETED
    if snapshot.get("status") == STATUS_DISABLED:
        return REASON_CODE_DISABLED
    expire_at = decode_time(snapshot.get("expire_at"))
    if expire_at is not None and expire_at <= now():
        return REASON_CODE_EXPIRED
    return None


def effective_status(code: AuthCode) -> str:
    """列表展示的实时状态，顺序：已禁用 → 已过期 → 已达上限 → 待启用 → 未生效 → 正常。"""
    current = now()
    if code.status == STATUS_DISABLED:
        return "disabled"
    if code.expire_at is not None and code.expire_at <= current:
        return STATUS_EXPIRED
    if code.max_usage and code.usage_count >= code.max_usage:
        return STATUS_EXHAUSTED
    if code.status == STATUS_PENDING:
        return "pending"
    if code.start_at is not None and code.start_at > current:
        return STATUS_NOT_STARTED
    return "active"


def status_conditions(current: datetime.datetime) -> dict[str, Q]:
    """实时状态的查询条件（与 effective_status 同样的顺序），列表按状态筛选时直接下推到数据库。"""
    expired = Q(expire_at__isnull=False, expire_at__lte=current)
    exhausted = Q(max_usage__gt=0, usage_count__gte=F("max_usage"))
    not_started = Q(start_at__isnull=False, start_at__gt=current)
    usable = ~Q(status=STATUS_DISABLED) & ~expired & ~exhausted
    return {
        "disabled": Q(status=STATUS_DISABLED),
        STATUS_EXPIRED: ~Q(status=STATUS_DISABLED) & expired,
        STATUS_EXHAUSTED: ~Q(status=STATUS_DISABLED) & ~expired & exhausted,
        "pending": usable & Q(status=STATUS_PENDING),
        STATUS_NOT_STARTED: usable & Q(status=STATUS_ACTIVE) & not_started,
        "active": usable & Q(status=STATUS_ACTIVE) & ~not_started,
    }


# ------------------------------------------------------------------ 统计
def dashboard_stats() -> dict:
    """工作台的授权码统计：{total, active, disabled, expiring_7d}。状态为"正常"且结束时间在 7 天内才算即将过期。"""
    current = now()
    conditions = status_conditions(current)
    deadline = current + datetime.timedelta(days=EXPIRING_DAYS)
    expiring_soon = conditions["active"] & Q(expire_at__isnull=False, expire_at__lte=deadline)
    return {
        "total": AuthCode.objects.count(),
        "active": AuthCode.objects.filter(conditions["active"]).count(),
        "disabled": AuthCode.objects.filter(conditions["disabled"]).count(),
        "expiring_7d": AuthCode.objects.filter(expiring_soon).count(),
    }


__all__ = [
    "AUTHZ_TTL",
    "EFFECTIVE_STATUSES",
    "STATUS_EXHAUSTED",
    "STATUS_EXPIRED",
    "STATUS_NOT_STARTED",
    "app_code_stats",
    "authorized_app_ids",
    "authz_snapshot",
    "code_problem",
    "dashboard_stats",
    "effective_status",
    "get_code",
    "invalidate_authz_cache",
    "invalidate_authz_caches",
    "problem_error",
    "remove_app_from_codes",
    "session_problem",
    "status_conditions",
]
