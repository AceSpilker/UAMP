"""管理员的权限点：所属角色权限点的并集（多角色取并集），带 Redis 短缓存。

- 每个请求都要读权限点，所以缓存 60 秒；正确性靠"谁改数据谁删键"保证，过期时间只是兜底
  （删除失败时脏数据最多存在 60 秒）；
- 角色的权限变更、管理员的角色分配变更之后立即失效，管理员的下一次请求即按新权限判断；
- 这里只存角色配置的权限点原文（可以含通配，如 app:*），是否覆盖某个权限点由 RolePermission 匹配。
"""
from __future__ import annotations

from common import cache
from common.cache import Keys
from common.permissions.catalog import ALL_PERMISSIONS, menus_for

from ..models import Admin, AdminRole

PERM_TTL = 60                           # 权限点缓存的存活时间（秒）


def get_permission_codes(admin_id: int) -> list[str]:
    """管理员所属角色的权限点并集（排序、去重）。每次请求时从缓存读取，未命中回查数据库并回填。"""
    admin_id = int(admin_id)
    key = Keys.admin_perms(admin_id)
    cached = cache.get(key)
    if isinstance(cached, list):
        return cached
    rows = AdminRole.objects.filter(admin_id=admin_id).values_list("role__permissions", flat=True)
    codes = sorted({str(code) for permissions in rows for code in (permissions or [])})
    cache.set(key, codes, PERM_TTL)
    return codes


def invalidate_permission_cache(admin_id: int | None = None, role_id: int | None = None) -> None:
    """权限点变更之后调用：按管理员失效（他的角色分配变了），或按角色失效（角色的权限变了）。

    按角色失效时连同已打了删除标记的关联一起查：角色刚被删除或刚从管理员身上移除时，
    这些管理员不再拥有该角色，但缓存里还是旧的权限点。
    """
    keys: list[str] = []
    if admin_id is not None:
        keys.append(Keys.admin_perms(int(admin_id)))
    if role_id is not None:
        admin_ids = AdminRole.all_objects.filter(role_id=role_id).values_list("admin_id", flat=True).distinct()
        keys += [Keys.admin_perms(int(owner_id)) for owner_id in admin_ids]
    cache.delete(*keys)


def invalidate_permission_caches(admin_ids) -> None:
    """一批管理员的权限点缓存失效。"""
    cache.delete(*[Keys.admin_perms(int(admin_id)) for admin_id in admin_ids or ()])


def admin_permissions(admin: Admin) -> list[str]:
    """管理员拥有的权限点（接口输出用）：超级管理员返回全部权限点，其他人返回角色权限点并集。"""
    if admin.is_superuser:
        return sorted(ALL_PERMISSIONS)
    return get_permission_codes(admin.pk)


def admin_menus(admin: Admin) -> list[str]:
    """管理员可以进入的页面键，顺序与后台菜单一致；超级管理员返回全部。"""
    if admin.is_superuser:
        return menus_for((), is_superuser=True)
    return menus_for(get_permission_codes(admin.pk))


def profile_data(admin: Admin) -> dict:
    """管理员信息 + 权限点 + 菜单（AdminProfile）：登录成功与"当前管理员"接口都返回它。"""
    return {
        "id": admin.pk,
        "username": admin.username,
        "display_name": admin.display_name,
        "is_superuser": bool(admin.is_superuser),
        "permissions": admin_permissions(admin),
        "menus": admin_menus(admin),
    }


__all__ = [
    "PERM_TTL",
    "admin_menus",
    "admin_permissions",
    "get_permission_codes",
    "invalidate_permission_cache",
    "invalidate_permission_caches",
    "profile_data",
]
