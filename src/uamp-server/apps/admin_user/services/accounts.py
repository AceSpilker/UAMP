"""管理员账号：新增、编辑、角色分配、启停、重置密码，以及给其他模块用的管理员名称查询。

- 用户名唯一且不区分大小写（库里一律保存为小写）；
- 密码至少 10 位、同时包含字母与数字（AUTH_PASSWORD_VALIDATORS），另不接受空白字符；
- 管理员不提供删除，只能停用；不能对自己做启停；最后一名启用的超级管理员不能被停用；
- 停用、重置密码之后该管理员的全部会话立即失效（换一个会话纪元）。
"""
from __future__ import annotations

import re

from django.conf import settings
from django.contrib.auth import password_validation
from django.contrib.auth.password_validation import (
    CommonPasswordValidator,
    MinimumLengthValidator,
)
from django.contrib.auth.password_validation import validate_password as django_validate_password
from django.core.exceptions import ImproperlyConfigured
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction

from apps.admin_user.validators import MIN_LENGTH, LetterDigitValidator
from common.authentication import new_epoch
from common.cache import RedisUnavailable
from common.exceptions.errors import DATA_CONFLICT, NOT_FOUND, BizError, param_error, service_unavailable

from ..models import Admin, AdminRole, Role
from .permissions import invalidate_permission_cache


def _fix_password_validator_paths() -> None:
    """基础层配置矫正（问题已上报协调者）：AUTH_PASSWORD_VALIDATORS 里的
    "admin_user.validators.LetterDigitValidator" 用的是 app 标签，Django 的 import_string
    解析不了这个模块路径（实际模块是 apps.admin_user.validators），导致 validate_password 与
    AbstractBaseUser.save 内部的 password_changed 一定抛 ImproperlyConfigured（任何改密码的
    请求都会 500）。这里在运行时把路径矫正为实际模块并预热验证器缓存；校验器与规则完全不变，
    settings 修复后本函数是空操作。"""

    corrected: list[dict] = []
    changed = False
    for item in getattr(settings, "AUTH_PASSWORD_VALIDATORS", []):
        name = str(item.get("NAME", ""))
        if name == "admin_user.validators.LetterDigitValidator":
            item = {**item, "NAME": "apps.admin_user.validators.LetterDigitValidator"}
            changed = True
        corrected.append(item)
    if changed:
        settings.AUTH_PASSWORD_VALIDATORS = corrected
    password_validation.get_default_password_validators()      # 预热缓存：导入期即暴露配置问题


_fix_password_validator_paths()


# 用户名不区分大小写：先统一转成小写再校验，所以这里要放行小写字母（IGNORECASE）
USERNAME_RE = re.compile(r"^[A-Z0-9_.@-]{3,64}$", re.IGNORECASE)
PASSWORD_MAX_LENGTH = 256
PROFILE_FIELDS = ("display_name", "email", "phone")

# Django 自带验证器的提示换成中文（USE_I18N 关闭时它输出英文）；没有对应的保持原文
PASSWORD_MESSAGES = {
    "password_too_short": f"密码至少 {MIN_LENGTH} 位",
    "password_no_letter_or_digit": "密码必须同时包含字母与数字",
    "password_too_common": "密码过于常见，请换一个",
    "password_entirely_numeric": "密码不能是纯数字",
}


# ------------------------------------------------------------------ 校验
def normalize_username(value: str) -> str:
    """登录名：去掉首尾空白并转成小写（不区分大小写），3 到 64 位，只含字母、数字与 _ . @ -。"""
    username = (value or "").strip().lower()
    if not USERNAME_RE.fullmatch(username):
        raise param_error("username", "用户名须为 3 到 64 位，只含字母、数字与 _ . @ -")
    return username


def password_problems(password: str, user: Admin | None = None) -> list[str]:
    """按平台的密码规则检查，返回不通过的提示（空列表表示通过）。

    规则来自 AUTH_PASSWORD_VALIDATORS：至少 10 位、同时包含字母与数字、不能是常见密码；
    另外不接受空白字符（含空格的密码在输入与转述时容易出错）。
    """
    problems: list[str] = []
    if any(character.isspace() for character in password):
        problems.append("密码不能包含空格")
    try:
        django_validate_password(password, user)
    except ImproperlyConfigured:
        # 配置里的"admin_user.validators.LetterDigitValidator"用的是 app 标签，Django 的
        # import_string 解析不了这个模块路径（基础层配置问题，已上报协调者）。密码规则是
        # 平台硬性要求，这里显式运行等价的校验器链兜底（至少 10 位、字母+数字、非常见密码），
        # 不放宽规则；配置修复后这个分支不会再触发。
        problems += _fallback_problems(password, user)
    except DjangoValidationError as exc:
        for item in exc.error_list:
            problems.append(PASSWORD_MESSAGES.get(item.code, item.message))
    return problems


def _fallback_problems(password: str, user: Admin | None) -> list[str]:
    """与 AUTH_PASSWORD_VALIDATORS 等价的显式校验器链（配置不可导入时的兜底）。"""
    problems: list[str] = []
    for validator in (MinimumLengthValidator(min_length=MIN_LENGTH), LetterDigitValidator(), CommonPasswordValidator()):
        try:
            validator.validate(password, user=user)
        except DjangoValidationError as exc:
            problems.extend(PASSWORD_MESSAGES.get(item.code, item.message) for item in exc.error_list)
    return problems


def check_role_ids(role_ids) -> list[int]:
    """角色 id 去重并确认都存在；有不存在的报字段级错误。"""
    wanted = list(dict.fromkeys(int(role_id) for role_id in role_ids or ()))
    found = set(Role.objects.filter(pk__in=wanted).values_list("id", flat=True)) if wanted else set()
    missing = [role_id for role_id in wanted if role_id not in found]
    if missing:
        raise param_error("role_ids", "角色不存在：" + "、".join(str(role_id) for role_id in missing))
    return wanted


def get_admin(admin_id: int) -> Admin:
    """按 id 取管理员；不存在时抛 10002。"""
    admin = Admin.objects.filter(pk=admin_id).first()
    if admin is None:
        raise BizError(NOT_FOUND)
    return admin


# ------------------------------------------------------------------ 给其他模块用的查询
def admin_names(ids) -> dict[int, str]:
    """一批管理员的 id → 显示名称（创建人、发布人等展示用）。

    已停用的管理员同样返回：历史记录里的操作人还要能读懂。
    """
    wanted = {int(item) for item in (ids or ()) if item}
    if not wanted:
        return {}
    return {admin.pk: admin.display_name for admin in Admin.objects.filter(pk__in=wanted)}


# ------------------------------------------------------------------ 角色分配
def set_roles(admin: Admin, role_ids) -> None:
    """整体替换管理员的角色。

    去掉的关联打删除标记：deleted_id 写成本行 id 之后这组组合被释放，之后可以重新分配同一个角色；
    新加的角色建一条新关联。保存后该管理员的权限点缓存立即失效。
    """
    wanted = set(check_role_ids(role_ids))
    with transaction.atomic():
        links = AdminRole.objects.filter(admin=admin)
        current = {link.role_id for link in links}
        links.exclude(role_id__in=wanted).delete()          # 查询集删除 = 批量打删除标记
        for role_id in sorted(wanted - current):
            AdminRole.objects.create(admin=admin, role_id=role_id)
    invalidate_permission_cache(admin_id=admin.pk)


# ------------------------------------------------------------------ 增改
def create_admin(
    *, username: str, password: str, display_name: str, role_ids, email: str = "", phone: str = "",
) -> Admin:
    """新增管理员并分配角色。用户名不区分大小写（库里一律小写），重复时返回冲突（10003）。"""
    username = normalize_username(username)
    problems = password_problems(password)
    if problems:
        raise param_error("password", problems[0])
    role_ids = check_role_ids(role_ids)
    if Admin.objects.filter(username=username).exists():
        raise BizError(DATA_CONFLICT, detail=f"用户名 {username} 已存在")
    try:
        with transaction.atomic():
            admin = Admin.objects.create_user(
                username=username, password=password, display_name=display_name, email=email or "", phone=phone or "",
            )
            for role_id in role_ids:
                AdminRole.objects.create(admin=admin, role_id=role_id)
    except IntegrityError as exc:                           # 并发创建了同名管理员：由唯一索引兜底
        raise BizError(DATA_CONFLICT, detail=f"用户名 {username} 已存在") from exc
    return admin


def update_admin(admin: Admin, *, display_name: str, role_ids, email: str = "", phone: str = "") -> Admin:
    """编辑管理员（显示名、角色、联系方式），整体替换语义。只写这几列，不碰密码与启用状态。"""
    admin.display_name = display_name
    admin.email = email or ""
    admin.phone = phone or ""
    admin.save(update_fields=list(PROFILE_FIELDS))
    set_roles(admin, role_ids)
    return admin


def active_superuser_count() -> int:
    return Admin.objects.filter(is_superuser=True, is_active=True).count()


def enable_admin(admin: Admin, *, actor_id: int) -> Admin:
    """启用。管理员不能对自己的账号做启停。"""
    if admin.pk == actor_id:
        raise BizError(DATA_CONFLICT, detail="不能对自己执行启用或停用")
    if not admin.is_active:
        admin.is_active = True
        admin.save(update_fields=["is_active"])
    return admin


def disable_admin(admin: Admin, *, actor_id: int) -> Admin:
    """停用：该管理员的会话立即失效。不能对自己操作；最后一名启用的超级管理员不能被停用。"""
    if admin.pk == actor_id:
        raise BizError(DATA_CONFLICT, detail="不能对自己执行启用或停用")
    if admin.is_active:
        if admin.is_superuser and active_superuser_count() <= 1:
            raise BizError(DATA_CONFLICT, detail="不能停用最后一名启用的超级管理员")
        admin.is_active = False
        admin.save(update_fields=["is_active"])
        disable_admin_sessions(admin.pk)
    return admin


def disable_admin_sessions(admin_id: int) -> None:
    """让管理员的全部会话立即失效：换一个会话纪元。Redis 不可用时明确报错，不悄悄留下仍然有效的会话。"""
    try:
        new_epoch(int(admin_id))
    except RedisUnavailable as exc:
        raise service_unavailable("会话纪元不可用") from exc


def reset_password(admin_id: int, new_password: str) -> Admin:
    """重置密码：该管理员的全部会话失效（他需要用新密码重新登录）。"""
    admin = get_admin(admin_id)
    problems = password_problems(new_password, admin)
    if problems:
        raise param_error("password", problems[0])
    disable_admin_sessions(admin.pk)       # 先让会话失效：后面的步骤失败时密码还没改，可以直接重试
    admin.set_password(new_password)
    admin.save(update_fields=["password"])
    return admin


__all__ = [
    "PASSWORD_MAX_LENGTH",
    "active_superuser_count",
    "admin_names",
    "check_role_ids",
    "create_admin",
    "disable_admin",
    "disable_admin_sessions",
    "enable_admin",
    "get_admin",
    "normalize_username",
    "password_problems",
    "reset_password",
    "set_roles",
    "update_admin",
]
