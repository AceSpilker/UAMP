"""管理员认证、管理员、角色的入参校验与出参序列化。

- 入参：格式与取值范围在这里校验，字段级提示用中文；业务规则（重名、内置角色保护、最后一名超级管理员）在服务层；
- 出参：Admin 只有契约里列出的字段，永远不输出密码哈希；Role 带管理员人数。
"""
from __future__ import annotations

from rest_framework import serializers

from .models import Admin, AdminRole, Role
from .services.accounts import PASSWORD_MAX_LENGTH, normalize_username, password_problems
from .services.roles import validate_permissions

REQUIRED = {"required": "这项是必填项", "blank": "这项不能为空", "null": "这项不能为空"}


def _check_password(value: str, user: Admin | None = None) -> str:
    """按平台的密码规则校验（至少 10 位、同时含字母与数字、不含空白字符），不通过时报在当前字段上。"""
    problems = password_problems(value, user)
    if problems:
        raise serializers.ValidationError(problems)
    return value


# ------------------------------------------------------------------ 管理员认证
class AdminProfileSerializer(serializers.Serializer):
    """AdminProfile：{id, username, display_name, is_superuser, permissions, menus}。"""

    id = serializers.IntegerField()
    username = serializers.CharField()
    display_name = serializers.CharField()
    is_superuser = serializers.BooleanField()
    permissions = serializers.ListField(child=serializers.CharField())
    menus = serializers.ListField(child=serializers.CharField())


class LoginSerializer(serializers.Serializer):
    """登录：{username, password}。"""

    username = serializers.CharField(max_length=64, error_messages=REQUIRED)
    password = serializers.CharField(max_length=PASSWORD_MAX_LENGTH, trim_whitespace=False, error_messages=REQUIRED)


class PasswordChangeSerializer(serializers.Serializer):
    """修改密码：{old_password, new_password}。原密码是否正确由服务层判断（40005）。"""

    old_password = serializers.CharField(max_length=PASSWORD_MAX_LENGTH, trim_whitespace=False, error_messages=REQUIRED)
    new_password = serializers.CharField(max_length=PASSWORD_MAX_LENGTH, trim_whitespace=False, error_messages=REQUIRED)

    def validate_new_password(self, value: str) -> str:
        return _check_password(value, self.context.get("user"))


class ResetPasswordSerializer(serializers.Serializer):
    """重置密码：{new_password}。"""

    new_password = serializers.CharField(max_length=PASSWORD_MAX_LENGTH, trim_whitespace=False, error_messages=REQUIRED)

    def validate_new_password(self, value: str) -> str:
        return _check_password(value, self.context.get("admin"))


# ------------------------------------------------------------------ 管理员
class AdminCreateSerializer(serializers.Serializer):
    """新增管理员：{username, password, display_name, role_ids[], email?, phone?}。"""

    username = serializers.CharField(max_length=64, error_messages=REQUIRED)
    password = serializers.CharField(max_length=PASSWORD_MAX_LENGTH, trim_whitespace=False, error_messages=REQUIRED)
    display_name = serializers.CharField(max_length=64, error_messages=REQUIRED)
    role_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, default=list)
    email = serializers.EmailField(required=False, allow_blank=True, max_length=128)
    phone = serializers.CharField(required=False, allow_blank=True, max_length=32)

    def validate_username(self, value: str) -> str:
        return normalize_username(value)                # 不区分大小写：规范化为小写

    def validate_password(self, value: str) -> str:
        return _check_password(value)


class AdminUpdateSerializer(serializers.Serializer):
    """编辑管理员（整体替换）：{display_name, role_ids, email?, phone?}。未出现的联系方式置空。"""

    display_name = serializers.CharField(max_length=64, error_messages=REQUIRED)
    role_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, default=list)
    email = serializers.EmailField(required=False, allow_blank=True, max_length=128)
    phone = serializers.CharField(required=False, allow_blank=True, max_length=32)


class AdminListQuerySerializer(serializers.Serializer):
    """管理员列表的筛选：keyword（用户名 / 显示名称）、is_active、ordering。"""

    keyword = serializers.CharField(required=False, allow_blank=True, max_length=64)
    is_active = serializers.BooleanField(required=False, allow_null=True)
    ordering = serializers.ChoiceField(
        choices=("id", "-id", "created_at", "-created_at", "last_login_at", "-last_login_at", "username", "-username"),
        default="-id",
        required=False,
    )


class AdminSerializer(serializers.ModelSerializer):
    """管理员（契约里的 Admin）：{id, username, display_name, email, phone, is_active, is_superuser, last_login_at,
    last_login_ip, roles: [{id, code, name}], is_self, created_at, updated_at}。不输出密码哈希。"""

    roles = serializers.SerializerMethodField()
    is_self = serializers.SerializerMethodField()

    class Meta:
        model = Admin
        fields = (
            "id", "username", "display_name", "email", "phone", "is_active", "is_superuser", "last_login_at",
            "last_login_ip", "roles", "is_self", "created_at", "updated_at",
        )

    def get_roles(self, obj: Admin) -> list[dict]:
        """所属角色。不走 obj.role_links：列表视图会 prefetch，编辑刚改过角色时缓存是旧的，会返回过期结果。"""
        links = AdminRole.objects.select_related("role").filter(admin=obj)
        ordered = sorted(links, key=lambda link: (link.role.sort, link.role_id))
        return [{"id": link.role_id, "code": link.role.code, "name": link.role.name} for link in ordered]

    def get_is_self(self, obj: Admin) -> bool:
        """是不是当前登录的管理员自己（前端据此禁用"停用自己"等操作）。"""
        user = getattr(self.context.get("request"), "user", None)
        return bool(user is not None and getattr(user, "is_authenticated", False) and user.pk == obj.pk)


# ------------------------------------------------------------------ 角色
class _RoleFieldsSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=64, error_messages=REQUIRED)
    description = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    permissions = serializers.ListField(child=serializers.CharField(max_length=64), required=False, default=list)
    sort = serializers.IntegerField(required=False, default=0, min_value=-(2**31), max_value=2**31 - 1)

    def validate_permissions(self, value: list) -> list[str]:
        return validate_permissions(value)              # 每一项都须是目录里的权限点或合法的通配形式


class RoleCreateSerializer(_RoleFieldsSerializer):
    """新增角色：{code, name, description?, permissions[], sort?}。code 创建后不可修改。"""

    code = serializers.CharField(max_length=64, error_messages=REQUIRED)


class RoleUpdateSerializer(_RoleFieldsSerializer):
    """编辑角色（整体替换）：{name, description?, permissions[], sort?}。"""


class RoleSerializer(serializers.ModelSerializer):
    """角色（契约里的 Role）：{id, code, name, description, permissions, is_builtin, sort, admin_count, …}。"""

    admin_count = serializers.SerializerMethodField()

    class Meta:
        model = Role
        fields = (
            "id", "code", "name", "description", "permissions", "is_builtin", "sort", "admin_count", "created_at",
            "updated_at",
        )

    def get_admin_count(self, obj: Role) -> int:
        """拥有这个角色的管理员人数（视图按当前结果一次算好放进 context）。"""
        return int(self.context.get("admin_counts", {}).get(obj.pk, 0))
