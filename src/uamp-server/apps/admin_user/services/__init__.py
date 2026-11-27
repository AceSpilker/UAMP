"""管理员与角色服务。

对外接口（其他模块按这些名字调用）：
- login / logout / change_password：管理员认证（登录、登出、改密）；
- reset_password(admin_id, new_password)、disable_admin_sessions(admin_id)：让某管理员的会话立即失效；
- get_permission_codes(admin_id) / invalidate_permission_cache(admin_id=None, role_id=None)：权限点与缓存；
- init_data()：幂等写入内置角色（init_data 命令调用，不依赖调用方导入本 app 的模型）；
- admin_names(ids)：管理员 id → 显示名称（创建人、发布人等展示用）。

后台守卫中间件（IP 名单、Origin 校验）与会话认证（CSRF、会话纪元）在公共层，这里不重复做。
"""
from .accounts import (
    admin_names,
    check_role_ids,
    create_admin,
    disable_admin,
    disable_admin_sessions,
    enable_admin,
    get_admin,
    normalize_username,
    password_problems,
    reset_password,
    set_roles,
    update_admin,
)
from .auth import change_password, login, logout, profile
from .permissions import (
    get_permission_codes,
    invalidate_permission_cache,
    invalidate_permission_caches,
    profile_data,
)
from .roles import (
    admin_role_codes,
    create_role,
    delete_role,
    init_data,
    role_admin_counts,
    update_role,
    validate_permissions,
)

__all__ = [
    "admin_names",
    "admin_role_codes",
    "change_password",
    "check_role_ids",
    "create_admin",
    "create_role",
    "delete_role",
    "disable_admin",
    "disable_admin_sessions",
    "enable_admin",
    "get_admin",
    "get_permission_codes",
    "init_data",
    "invalidate_permission_cache",
    "invalidate_permission_caches",
    "login",
    "logout",
    "normalize_username",
    "password_problems",
    "profile",
    "profile_data",
    "reset_password",
    "role_admin_counts",
    "set_roles",
    "update_admin",
    "update_role",
    "validate_permissions",
]
