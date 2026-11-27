"""角色的规则：权限点校验、内置角色的保护、管理员的角色、初始化数据。

- 权限点格式为 模块:资源:动作；角色是权限点的集合，支持通配：*、模块:*、模块:资源:*；
- 内置角色 SUPER_ADMIN 不可修改、不可删除；其余内置角色不可删除但权限可按需调整；
- 角色编码创建后不可修改，删除后仍然占用。
"""
from __future__ import annotations

import re

from django.db import IntegrityError, transaction
from django.db.models import Count

from common.exceptions.errors import DATA_CONFLICT, BizError, param_error
from common.permissions.catalog import ALL_PERMISSIONS, PERMISSIONS

from ..models import AdminRole, Role
from .permissions import invalidate_permission_cache

SUPER_ADMIN_CODE = "SUPER_ADMIN"
ROLE_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")

# 内置角色（init_data 幂等写入）。权限点以目录为准：这里出现的一定是目录里有的
BUILTIN_ROLES: tuple[dict, ...] = (
    {
        "code": "SUPER_ADMIN",
        "name": "超级管理员",
        "description": "内置角色：全部权限，由 is_superuser 标记决定",
        "permissions": ["*"],
        "sort": 10,
    },
    {
        "code": "ADMIN",
        "name": "普通管理员",
        "description": "内置角色：应用、授权、代理规则的查看与编辑，不含配置发布与系统管理",
        "permissions": [
            "app:*",
            "auth:code:list", "auth:code:view", "auth:code:create", "auth:code:update", "auth:code:delete",
            "auth:code:enable", "auth:code:extend", "auth:code:assign", "auth:usage:list",
            "proxy:rule:*",
        ],
        "sort": 20,
    },
)
BUILTIN_CODES = tuple(preset["code"] for preset in BUILTIN_ROLES)
EDIT_FIELDS = ("name", "description", "permissions", "sort")


# ------------------------------------------------------------------ 权限点
def permission_problem(text: str) -> str | None:
    """一个权限点是否合法：完整权限点，或 *、模块:*、模块:资源:* 三种通配之一。合法返回 None，否则返回原因。"""
    if text == "*":
        return None
    parts = text.split(":")
    if len(parts) == 2 and parts[1] == "*" and parts[0] in PERMISSIONS:
        return None
    if len(parts) == 3 and parts[0] in PERMISSIONS and parts[1] in PERMISSIONS[parts[0]] and (
        parts[2] == "*" or text in ALL_PERMISSIONS
    ):
        return None
    return f"权限点 {text} 不存在"


def validate_permissions(values) -> list[str]:
    """校验角色的权限点数组：去重并保持原顺序；任何一项不合法都报字段级错误。"""
    if not isinstance(values, (list, tuple)):
        raise param_error("permissions", "权限点须是数组")
    result: list[str] = []
    for item in values:
        text = str(item).strip()
        problem = permission_problem(text)
        if problem:
            raise param_error("permissions", problem)
        if text not in result:
            result.append(text)
    return result


# ------------------------------------------------------------------ 内置角色与删除条件
def is_protected(role: Role) -> bool:
    """内置的超级管理员角色：不可修改、不可删除（权限由 is_superuser 标记决定，不看权限点）。"""
    return role.code == SUPER_ADMIN_CODE


def delete_blocker(role: Role) -> str | None:
    """角色不能删除的原因；可以删除时返回 None。内置角色不可删；仍有管理员使用时不可删。"""
    if role.is_builtin:
        return "内置角色不可删除"
    count = role_admin_counts([role.pk]).get(role.pk, 0)
    if count:
        return f"仍有 {count} 名管理员使用该角色，请先解除分配"
    return None


def normalize_role_code(value: str) -> str:
    code = (value or "").strip().upper()
    if not ROLE_CODE_RE.fullmatch(code):
        raise param_error("code", "角色编码须以字母开头，只含大写字母、数字与下划线，长度 2 到 64")
    return code


# ------------------------------------------------------------------ 查询
def role_admin_counts(role_ids=None) -> dict[int, int]:
    """一批角色各自的管理员人数：{role_id: 人数}（同一名管理员只算一次）。"""
    links = AdminRole.objects.all()
    if role_ids is not None:
        links = links.filter(role_id__in=[int(role_id) for role_id in role_ids or ()])
    rows = links.values_list("role_id").annotate(total=Count("admin_id", distinct=True))
    return dict(rows)


def admin_role_codes(admin_id: int) -> list[str]:
    """管理员所属角色的编码，按角色的排序输出。"""
    rows = (
        AdminRole.objects.filter(admin_id=admin_id)
        .values_list("role__code", flat=True)
        .order_by("role__sort", "role__id")
    )
    return list(rows)


# ------------------------------------------------------------------ 增删改
def create_role(payload: dict) -> Role:
    """新增角色。code 创建后不可修改，删除后仍然占用，所以查重时连同已删除的一起查。"""
    code = normalize_role_code(payload.get("code", ""))
    if code in BUILTIN_CODES:
        raise param_error("code", f"角色编码 {code} 为内置角色保留")
    if Role.all_objects.filter(code=code).exists():
        raise BizError(DATA_CONFLICT, detail=f"角色编码 {code} 已存在")
    role = Role(
        code=code,
        name=payload["name"],
        description=payload.get("description") or "",
        permissions=validate_permissions(payload.get("permissions") or []),
        sort=int(payload.get("sort") or 0),
    )
    try:
        role.save()
    except IntegrityError as exc:                         # 并发创建了同一个编码：由唯一索引兜底
        raise BizError(DATA_CONFLICT, detail=f"角色编码 {code} 已存在") from exc
    return role


def update_role(role: Role, payload: dict) -> Role:
    """编辑角色（名称、说明、权限点、排序）。内置的超级管理员角色不能改；保存后管理员的权限缓存立即失效。"""
    if is_protected(role):
        raise BizError(DATA_CONFLICT, detail="内置的超级管理员角色不可修改")
    for field in EDIT_FIELDS:
        setattr(role, field, payload[field])
    role.permissions = validate_permissions(role.permissions)
    role.save(update_fields=list(EDIT_FIELDS))
    invalidate_permission_cache(role_id=role.pk)
    return role


def delete_role(role: Role) -> None:
    """删除角色：它与全部管理员的关联一并打删除标记。仍有管理员使用时不能删。"""
    reason = delete_blocker(role)
    if reason:
        raise BizError(DATA_CONFLICT, detail=reason)
    with transaction.atomic():
        AdminRole.objects.filter(role=role).delete()     # 查询集删除 = 批量打删除标记
        role.delete()                                    # 逻辑删除；编码仍然占用
    invalidate_permission_cache(role_id=role.pk)         # 关联（含已打标记的）对应的管理员缓存全部失效


# ------------------------------------------------------------------ 初始化
def init_data() -> list[str]:
    """幂等写入内置角色，返回本次新建或恢复的角色编码。

    - 没有这个编码的角色：按预设新建（is_builtin）；
    - 这个编码只剩一条打了删除标记的记录（初始化之前有人建过同名的自定义角色又删了）：恢复成内置角色，
      名称、说明、权限点、排序按预设写入；
    - 已存在且未删除的角色一律不动：管理员可能调整过它的名称或权限。
    """
    existing = {role.code: role for role in Role.all_objects.filter(code__in=BUILTIN_CODES)}
    created: list[str] = []
    for preset in BUILTIN_ROLES:
        role = existing.get(preset["code"])
        if role is not None and not role.is_deleted:
            continue                                     # 已齐全：不覆盖
        restore = role is not None
        if role is None:
            role = Role(code=preset["code"], is_builtin=True)
        role.is_deleted = False
        role.is_builtin = True
        role.name = preset["name"]
        role.description = preset["description"]
        role.permissions = list(preset["permissions"])
        role.sort = int(preset["sort"])
        try:
            with transaction.atomic():
                role.save()
        except IntegrityError:
            continue                                     # 并发执行时已被写入
        created.append(role.code)
        if restore:
            invalidate_permission_cache(role_id=role.pk)
    return created


__all__ = [
    "BUILTIN_CODES",
    "BUILTIN_ROLES",
    "SUPER_ADMIN_CODE",
    "admin_role_codes",
    "create_role",
    "delete_blocker",
    "delete_role",
    "init_data",
    "is_protected",
    "normalize_role_code",
    "permission_problem",
    "role_admin_counts",
    "update_role",
    "validate_permissions",
]
