"""门户接口的入参校验与出参序列化：平台公开信息、验证授权码、会话信息。

字段形状以接口字段契约为准：PlatformInfo、PortalSession。会话令牌只走 HttpOnly Cookie，
任何响应体里都不出现令牌。
"""
from __future__ import annotations

from rest_framework import serializers

from apps.authorization.services import authorized_app_ids, get_code
from apps.system.services import get_configs
from common.validators import validate_redirect

PLATFORM_KEYS = (
    "name", "name_en", "logo", "default_locale", "icp_number", "icp_link", "police_record_number", "police_record_url",
)
DEFAULT_PAGE_KEY = "portal.default_page"
FALLBACK_PAGE = "/portal"
REQUIRED = {"required": "这项是必填项", "blank": "这项不能为空", "null": "这项不能为空"}


class PlatformInfoSerializer(serializers.Serializer):
    """PlatformInfo：验证页与登录页、页脚用的平台公开信息。"""

    name = serializers.CharField()
    name_en = serializers.CharField()
    logo = serializers.CharField()
    default_locale = serializers.CharField()
    icp_number = serializers.CharField()
    icp_link = serializers.CharField()
    police_record_number = serializers.CharField()
    police_record_url = serializers.CharField()


class VerifySerializer(serializers.Serializer):
    """验证授权码：{code}。大小写与分隔符由服务层规范化，这里只要求非空。"""

    code = serializers.CharField(trim_whitespace=False, max_length=128, error_messages=REQUIRED)


class PortalSessionSerializer(serializers.Serializer):
    """PortalSession：当前会话。"""

    name = serializers.CharField()                       # 授权码名称
    logged_in_at = serializers.DateTimeField()           # 登录时间
    expires_at = serializers.DateTimeField()             # 过期时间（随活动自动顺延）
    last_seen_at = serializers.DateTimeField()
    duration_minutes = serializers.IntegerField()        # 会话时长（分钟），登录时取自授权码
    ip = serializers.CharField()
    device = serializers.CharField()
    app_count = serializers.IntegerField()


class RenewResultSerializer(serializers.Serializer):
    """续期心跳的返回：{expires_at, duration_minutes}。"""

    expires_at = serializers.DateTimeField()
    duration_minutes = serializers.IntegerField()


def platform_info() -> dict:
    """平台公开信息，全部取自系统参数（platform.*）。参数表还没有数据时取默认值。"""
    configs = get_configs()
    return PlatformInfoSerializer({key: configs.get(f"platform.{key}") or "" for key in PLATFORM_KEYS}).data


def redirect_target(raw: str | None) -> str:
    """验证成功后的跳转地址：只接受以单个 / 开头的站内路径（防止被利用为开放重定向），否则进入默认门户页面。"""
    default_page = validate_redirect(get_configs().get(DEFAULT_PAGE_KEY)) or FALLBACK_PAGE
    return validate_redirect(raw) or default_page


def portal_session_data(store) -> dict:
    """会话信息：名称取自授权码，过期时间与时长取自会话，登录时间 / IP / 设备取自会话记录。"""
    row = store.ensure_row()
    code = get_code(store.code_id)
    return PortalSessionSerializer({
        "name": code.name if code is not None else "",
        "logged_in_at": row.created_at if row is not None else None,
        "expires_at": store.expires_at,
        "last_seen_at": store.last_seen_at,
        "duration_minutes": store.duration_minutes,
        "ip": row.ip if row is not None else "",
        "device": row.device if row is not None else "",
        "app_count": len(authorized_app_ids(store.code_id)),
    }).data


__all__ = [
    "PlatformInfoSerializer",
    "PortalSessionSerializer",
    "RenewResultSerializer",
    "VerifySerializer",
    "platform_info",
    "portal_session_data",
    "redirect_target",
]
