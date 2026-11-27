"""授权会话服务：SessionStore（创建、加载、续期、结束）与访问鉴权、批量吊销。

对外接口（其他模块按这些名字调用）：
- SessionStore.load(token)：按 Cookie 里的令牌加载在线会话，Redis 未命中时回查 MySQL 并回填；
- check_access / resolve_app：内部鉴权接口的核对逻辑；
- load_or_none / revoke_session / revoke_code_sessions / online_session_count：会话的加载、结束与计数。

authorization 的服务在模块顶层引用本包；本包对 authorization 的引用全部写在函数内部。
"""
from .access import (  # noqa: F401
    AccessResult,
    active_session_code_ids,
    check_access,
    code_sessions,
    expire_due_sessions,
    forbidden_reason,
    load_or_none,
    online_session_count,
    online_session_counts,
    resolve_app,
    revoke_code_sessions,
    revoke_session,
    revoke_sessions_past,
    sessions_by_ids,
    strip_query,
)
from .session import (  # noqa: F401
    COOKIE_NAME,
    REASON_CODE_DELETED,
    REASON_CODE_DISABLED,
    REASON_CODE_EXPIRED,
    REASON_CODE_REISSUED,
    REASON_EXPIRED,
    REASON_LOGOUT,
    REASON_REVOKED_BY_ADMIN,
    STATUS_ACTIVE,
    STATUS_ENDED,
    STATUS_EXPIRED,
    STATUS_REVOKED,
    SessionStore,
    hash_token,
)
