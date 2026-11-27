"""应用分组与应用菜单管理的入参与出参。

本组四个管理模块的序列化器共用这里的小工具（field 与中文错误文案）：DRF 自带的类型错误文案是英文，
平台关闭了国际化，所以逐个字段换成中文。分组是依赖最底层的模块，放在这里不会形成循环导入。
"""
from __future__ import annotations

import re

from rest_framework import serializers

from common.exceptions.errors import param_error

from .models import AppGroup
from .services import app_count

MESSAGES = {
    "required": "不能为空",
    "null": "不能为 null",
    "blank": "不能为空字符串",
    "invalid": "格式不正确",
    "max_length": "长度不能超过 {max_length} 个字符",
    "min_value": "不能小于 {min_value}",
    "max_value": "不能大于 {max_value}",
    "max_string_length": "长度不能超过 {max_string_length} 个字符",
    "not_a_list": "必须是数组",
    "not_a_dict": "必须是对象",
    "empty": "不能为空",
}
Int = serializers.IntegerField
Char = serializers.CharField
Bool = serializers.BooleanField


def field(cls, **kwargs) -> serializers.Field:
    """带中文错误文案的字段。"""
    return cls(error_messages=MESSAGES, **kwargs)


def clean_text(value, *, maximum: int, name: str, label: str, required: bool = False) -> str | None:
    """可选文本字段：去掉首尾空白，空串按 null 存。"""
    text = str(value or "").strip()
    if not text:
        if required:
            raise param_error(name, f"{label}不能为空")
        return None
    if len(text) > maximum:
        raise param_error(name, f"{label}不能超过 {maximum} 个字符")
    return text


# ------------------------------------------------------------------ 分组
GROUP_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")


def validate_group_code(value: str) -> str:
    if not GROUP_CODE_RE.fullmatch(str(value or "")):
        raise param_error("code", "分组编码须为 2–64 位大写字母、数字与下划线，并以字母开头")
    return value


class AppGroupInputSerializer(serializers.Serializer):
    """分组的入参。PUT 为整体替换语义：未出现的可选项回到默认值；code 只在新增时使用（创建后不可修改）。"""

    code = field(Char, required=False, max_length=64)
    name = field(Char, max_length=64)
    icon = field(Char, required=False, allow_null=True, allow_blank=True, max_length=256, default=None)
    description = field(Char, required=False, allow_null=True, allow_blank=True, max_length=255, default=None)
    sort = field(Int, required=False, default=0)
    is_active = field(Bool, required=False, default=True)

    def validate_code(self, value):
        return validate_group_code(value)

    def validate_name(self, value):
        return clean_text(value, maximum=64, name="name", label="分组名称", required=True)

    def validate_icon(self, value):
        return clean_text(value, maximum=256, name="icon", label="图标")

    def validate_description(self, value):
        return clean_text(value, maximum=255, name="description", label="说明")

    def validate(self, attrs):
        if self.instance is None and not self.partial and not attrs.get("code"):
            raise param_error("code", "必填")
        return attrs


class AppGroupSerializer(serializers.Serializer):
    """分组出参（AppGroup）。app_count 取查询上的注解；单个对象没有注明时现查一次。"""

    id = Int(read_only=True)
    code = Char(read_only=True)
    name = Char(read_only=True)
    icon = Char(read_only=True, allow_null=True)
    description = Char(read_only=True, allow_null=True)
    sort = Int(read_only=True)
    is_active = Bool(read_only=True)
    is_builtin = Bool(read_only=True)
    app_count = serializers.SerializerMethodField()
    created_by = Int(read_only=True)
    created_by_name = serializers.SerializerMethodField()
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    def get_app_count(self, obj) -> int:
        count = getattr(obj, "app_count", None)
        return int(count) if count is not None else app_count(obj.pk)

    def get_created_by_name(self, obj) -> str | None:
        """创建人显示名（列表页"创建人"列）；系统或查不到时为 null。延迟导入认证授权组的服务。"""
        if not obj.created_by:
            return None
        from apps.admin_user.services import admin_names  # 认证授权组提供；缺失时显示 null

        return admin_names([obj.created_by]).get(obj.created_by)


class GroupOrderSerializer(serializers.Serializer):
    id = field(Int, min_value=1)
    sort = field(Int)


class GroupSortSerializer(serializers.Serializer):
    """PUT app-groups/sort/：{orders: [{id, sort}]}"""

    orders = field(serializers.ListField, child=GroupOrderSerializer())


# ------------------------------------------------------------------ 应用菜单管理
class MenuAppInputSerializer(serializers.Serializer):
    """菜单里一个应用：只提交要改的字段（sort、show_in_portal、group_id；group_id 为 null 表示移出分组）。"""

    id = field(Int, min_value=1)
    sort = field(Int, required=False)
    show_in_portal = field(Bool, required=False)
    group_id = field(Int, required=False, allow_null=True, min_value=1)


class PortalMenuSerializer(serializers.Serializer):
    """PUT portal-menus/：{groups: [{id, sort}], apps: [{id, sort, show_in_portal, group_id}]}"""

    groups = field(serializers.ListField, required=False, default=list, child=GroupOrderSerializer())
    apps = field(serializers.ListField, required=False, default=list, child=MenuAppInputSerializer())


class MenuAppSerializer(serializers.Serializer):
    id = Int(read_only=True)
    code = Char(read_only=True)
    name = Char(read_only=True)
    icon = Char(read_only=True, allow_null=True)
    sort = Int(read_only=True)
    show_in_portal = Bool(read_only=True)
    is_active = Bool(read_only=True)
    group_id = Int(read_only=True, allow_null=True)


class MenuGroupSerializer(serializers.Serializer):
    """菜单里的一个分组（MenuGroup）：{id, code, name, icon, sort, is_active, apps: MenuApp[]}

    输入是 portal_menu_data() 的一项：{"group": AppGroup, "apps": [Application]}。
    """

    id = Int(source="group.id", read_only=True)
    code = Char(source="group.code", read_only=True)
    name = Char(source="group.name", read_only=True)
    icon = Char(source="group.icon", read_only=True)
    sort = Int(source="group.sort", read_only=True)
    is_active = Bool(source="group.is_active", read_only=True)
    apps = serializers.SerializerMethodField()

    def get_apps(self, obj) -> list[dict]:
        return MenuAppSerializer(obj["apps"], many=True).data


def group_data(group: AppGroup) -> dict:
    return AppGroupSerializer(group).data


__all__ = [
    "MESSAGES",
    "AppGroup",
    "AppGroupInputSerializer",
    "AppGroupSerializer",
    "Bool",
    "Char",
    "GroupSortSerializer",
    "Int",
    "MenuAppSerializer",
    "MenuGroupSerializer",
    "PortalMenuSerializer",
    "clean_text",
    "field",
    "group_data",
    "validate_group_code",
]
