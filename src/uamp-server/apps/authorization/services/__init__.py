"""授权码服务：生成与验证、有效性判定、授权范围、会话吊销、使用记录。

对外接口（其他模块按这些名字调用）：
- verify(raw_code, ip, user_agent)：验证授权码并创建会话；
- code_problem(code) / effective_status(code)：授权码的实时有效性；
- authorized_app_ids(code_id) / invalidate_authz_cache(code_id) / remove_app_from_codes(app_id)：授权范围与缓存；
- online_session_count(code_id) / revoke_code_sessions(code_id, reason)：在线会话计数与批量吊销；
- dashboard_stats() / app_code_stats(app_id)：工作台与删除确认框用的统计。

依赖方向：authorization 在模块顶层引用 permission 的会话服务；permission 对本包的引用全部写在函数内部。
"""
from apps.permission.services.access import online_session_count, revoke_code_sessions
from common.exceptions.errors import BizError, param_error

from .authz import (
    app_code_stats,
    authorized_app_ids,
    authz_snapshot,
    code_problem,
    dashboard_stats,
    effective_status,
    get_code,
    invalidate_authz_cache,
    invalidate_authz_caches,
    problem_error,
    remove_app_from_codes,
    session_problem,
)
from .code import code_hint, custom_problem, display, format_hint, generate, hash_code, normalize, validate_custom
from .manage import (
    assign_apps,
    assigned_apps,
    code_stats,
    create_codes,
    default_duration,
    default_prefix,
    delete_code,
    disable_code,
    enable_code,
    extend_code,
    reissue_code,
    reissue_codes,
    revoke_sessions,
    update_code,
)
from .usage import record_usage
from .verify import verify

__all__ = [
    "BizError",
    "app_code_stats",
    "assign_apps",
    "assigned_apps",
    "authorized_app_ids",
    "authz_snapshot",
    "code_hint",
    "code_problem",
    "code_stats",
    "create_codes",
    "custom_problem",
    "dashboard_stats",
    "default_duration",
    "default_prefix",
    "delete_code",
    "disable_code",
    "display",
    "effective_status",
    "enable_code",
    "extend_code",
    "format_hint",
    "generate",
    "get_code",
    "hash_code",
    "invalidate_authz_cache",
    "invalidate_authz_caches",
    "normalize",
    "online_session_count",
    "param_error",
    "problem_error",
    "record_usage",
    "reissue_code",
    "reissue_codes",
    "remove_app_from_codes",
    "revoke_code_sessions",
    "revoke_sessions",
    "session_problem",
    "update_code",
    "validate_custom",
    "verify",
]
