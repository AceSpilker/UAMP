"""应用访问鉴权：会话 → 授权码 → 应用授权；以及会话的批量结束（授权码管理、定时任务都调用这里）。

鉴权接口是每个应用请求都会走的热路径：三层缓存（会话热数据 → 授权范围 → 启用应用）都命中时不访问 MySQL。
缓存的正确性靠"写操作主动失效"保证，过期时间只是兜底。

分层约定：本模块在模块顶层不引用 authorization / application / proxy 的服务（它们都在函数内部延迟导入），
authorization 的服务可以在模块顶层引用本模块与 session 模块，两个 app 之间不会形成循环导入。
导入本模块不访问数据库与 Redis。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from django.db.models import Count

from common import cache
from common.cache import Keys
from common.exceptions.errors import APP_DISABLED, APP_FORBIDDEN
from common.utils.time import now

from ..models import STATUS_ACTIVE, STATUS_EXPIRED, STATUS_REVOKED, AuthSession
from .session import REASON_EXPIRED, REASON_REVOKED_BY_ADMIN, SessionStore

BATCH_SIZE = 1000                       # 定时任务每批更新的行数：不产生大事务


# ------------------------------------------------------------------ 加载与统计
def load_or_none(token: str) -> SessionStore | None:
    """按 Cookie 里的令牌加载在线会话；没有、已结束或已过期时返回 None。"""
    return SessionStore.load(token)


def online_session_count(code_id: int, *, exclude_id: int | None = None) -> int:
    """授权码当前的在线会话数：状态为 active 且未过期。exclude_id 用来排除调用方自己的那个会话。"""
    queryset = AuthSession.objects.filter(code_id=code_id, status=STATUS_ACTIVE, expires_at__gt=now())
    if exclude_id is not None:
        queryset = queryset.exclude(pk=exclude_id)
    return queryset.count()


def active_session_code_ids() -> list[int]:
    """还有在线会话的授权码 id（定时任务据此核对授权码是否仍然有效）。"""
    return list(AuthSession.objects.filter(status=STATUS_ACTIVE).values_list("code_id", flat=True).distinct())


def online_session_counts(code_ids) -> dict[int, int]:
    """一批授权码各自的在线会话数：{code_id: 数量}，没有在线会话的授权码不出现在结果里。"""
    ids = [int(code_id) for code_id in code_ids or ()]
    if not ids:
        return {}
    rows = (
        AuthSession.objects.filter(code_id__in=ids, status=STATUS_ACTIVE, expires_at__gt=now())
        .values_list("code_id")
        .annotate(total=Count("id"))
        .values_list("code_id", "total")
    )
    return dict(rows)


def sessions_by_ids(session_ids) -> dict[int, AuthSession]:
    """按 id 取会话记录（含已过了保留期被打上删除标记的，历史记录仍要能显示）。"""
    ids = [int(session_id) for session_id in session_ids or () if session_id]
    if not ids:
        return {}
    return {row.pk: row for row in AuthSession.all_objects.filter(pk__in=ids)}


def code_sessions(code_id: int, status: str | None = STATUS_ACTIVE):
    """某个授权码的会话列表（默认只取在线会话；status 为 None 表示全部）。返回查询集，供调用方分页。"""
    queryset = AuthSession.objects.filter(code_id=code_id)
    if status:
        queryset = queryset.filter(status=status)
    return queryset.order_by("-created_at", "-id")


# ------------------------------------------------------------------ 结束与吊销
def _revoke_queryset(queryset, reason: str) -> int:
    """批量吊销：先删 Redis 键，再把 active 会话置为 revoked。返回受影响的会话数。"""
    hashes = list(queryset.values_list("token_hash", flat=True))
    if not hashes:
        return 0
    cache.delete(*[Keys.session(token_hash) for token_hash in hashes])
    current = now()
    return queryset.update(status=STATUS_REVOKED, end_reason=reason, ended_at=current, updated_at=current)


def revoke_session(session_id: int, reason: str = REASON_REVOKED_BY_ADMIN) -> bool:
    """强制下线单个会话。返回它是否原本是在线会话（已经结束的返回 False）。"""
    row = AuthSession.objects.filter(pk=session_id, status=STATUS_ACTIVE).first()
    if row is None:
        return False
    cache.delete(Keys.session(row.token_hash))
    current = now()
    updated = AuthSession.objects.filter(pk=session_id, status=STATUS_ACTIVE).update(
        status=STATUS_REVOKED, end_reason=reason, ended_at=current, updated_at=current,
    )
    return bool(updated)


def revoke_code_sessions(code_id: int, reason: str) -> int:
    """结束授权码下的全部在线会话（禁用、过期、重新签发、删除授权码时调用）。返回受影响的会话数。"""
    return _revoke_queryset(AuthSession.objects.filter(code_id=code_id, status=STATUS_ACTIVE), reason)


def revoke_sessions_past(code_id: int, expire_at, reason: str) -> int:
    """结束授权码下过期时间晚于 expire_at 的在线会话（授权码有效期被缩短时调用）。expire_at 为空表示不限。"""
    if expire_at is None:
        return 0
    queryset = AuthSession.objects.filter(code_id=code_id, status=STATUS_ACTIVE, expires_at__gt=expire_at)
    return _revoke_queryset(queryset, reason)


def expire_due_sessions(*, batch_size: int = BATCH_SIZE) -> int:
    """把已过期的 active 会话落库为 expired：按主键分批 UPDATE，不产生大事务，也不做物理删除。

    Redis 键的存活期就是会话的剩余有效期，到期已自动消失，这里不需要再删键。
    返回置为 expired 的会话数；重复执行是幂等的。
    """
    total = 0
    while True:
        ids = list(
            AuthSession.objects.filter(status=STATUS_ACTIVE, expires_at__lte=now())
            .order_by("id")
            .values_list("id", flat=True)[:batch_size]
        )
        if not ids:
            return total
        current = now()
        total += AuthSession.objects.filter(id__in=ids, status=STATUS_ACTIVE).update(
            status=STATUS_EXPIRED, end_reason=REASON_EXPIRED, ended_at=current, updated_at=current,
        )


# ------------------------------------------------------------------ 鉴权
@dataclass(frozen=True)
class AccessResult:
    """鉴权结论：status 是给 Nginx 的状态码（200 / 401 / 403）。"""

    status: int
    session: SessionStore | None = None
    app: Any | None = None
    reason: int | None = None             # 403 时的业务错误码：20012 不在授权范围 / 20013 应用已停用

    @property
    def allowed(self) -> bool:
        return self.status == 200


def strip_query(uri: str) -> str:
    """去掉查询串：匹配代理规则只看路径。"""
    return (uri or "").split("?", 1)[0]


def resolve_app(original_uri: str) -> tuple[Any | None, bool]:
    """按原始 URI 找到应用。返回 (应用, 是否启用)：匹配不到规则、规则或应用不存在时应用为 None。

    应用与代理规则属于别的模块，只调用它们的服务（延迟导入）。
    """
    from apps.application.services import apps_by_ids, list_active_app_ids
    from apps.proxy.services import match_rule

    rule = match_rule(strip_query(original_uri))
    if rule is None or not getattr(rule, "is_active", True):
        return None, False
    app = apps_by_ids({rule.application_id}).get(rule.application_id)
    if app is None:
        return None, False
    enabled = bool(app.is_active) and app.id in set(list_active_app_ids())
    return app, enabled


def check_access(token: str, original_uri: str) -> AccessResult:
    """鉴权接口的四步核对，任何一步不通过立即返回，不进入下一步。

    ① 会话是否存在且未过期 → 401
    ② 授权码当前是否有效（状态、有效期）→ 401，并结束该会话
    ③ 按原始 URI 匹配到的应用是否已启用 → 403（"是否显示在门户"只影响菜单，不影响直接访问）
    ④ 该应用是否在授权码的授权范围内 → 403
    通过后记一次活动（自动续期）。
    """
    session = SessionStore.load(token)
    if session is None:
        return AccessResult(status=401)

    reason = session.code_problem()
    if reason:
        SessionStore.revoke(session, reason=reason)
        return AccessResult(status=401, session=session)

    app, enabled = resolve_app(original_uri)
    if app is None or not enabled:
        return AccessResult(status=403, session=session, reason=APP_DISABLED)

    if app.id not in session.app_ids():
        return AccessResult(status=403, session=session, reason=APP_FORBIDDEN)

    if not SessionStore.touch(session):
        return AccessResult(status=401, session=session)
    return AccessResult(status=200, session=session, app=app)


def forbidden_reason(token: str, original_uri: str) -> int:
    """鉴权已经返回 403 之后，判断具体原因：应用已停用（20013）还是不在授权范围内（20012）。

    调用方拿不到上一步的结论（Nginx 的 error_page 另起了一个请求），这里按同样的规则重新判断一次。
    """
    session = SessionStore.load(token)
    if session is None:
        return APP_FORBIDDEN
    _app, enabled = resolve_app(original_uri)
    if not enabled:
        return APP_DISABLED
    return APP_FORBIDDEN


__all__ = [
    "AccessResult",
    "active_session_code_ids",
    "check_access",
    "code_sessions",
    "expire_due_sessions",
    "forbidden_reason",
    "load_or_none",
    "online_session_count",
    "online_session_counts",
    "resolve_app",
    "revoke_code_sessions",
    "revoke_session",
    "revoke_sessions_past",
    "sessions_by_ids",
    "strip_query",
]
