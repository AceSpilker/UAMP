"""配置历史的入参（发布 / 回滚 / 校验的请求体）与出参（HistoryItem）。"""
from __future__ import annotations

from rest_framework import serializers

from apps.app_group.serializers import Bool, Char, Int, field
from common.exceptions.errors import param_error

from .exceptions import ROLLED_BACK
from .models import ConfigHistory


class ValidateSerializer(serializers.Serializer):
    """POST config/validate/：{rules_hash}"""

    rules_hash = field(Char, max_length=64)


class PublishSerializer(ValidateSerializer):
    """POST config/publish/：{rules_hash, confirmed: true}。页面确认框勾选后才允许 confirmed = true。"""

    confirmed = field(Bool)

    def validate_confirmed(self, value):
        if not value:
            raise param_error("confirmed", "发布前需要确认变更清单（confirmed 必须为 true）")
        return value


class RollbackSerializer(serializers.Serializer):
    """POST config/rollback/：{version_id, confirmed: true}"""

    version_id = field(Int, min_value=1)
    confirmed = field(Bool)

    def validate_confirmed(self, value):
        if not value:
            raise param_error("confirmed", "回滚前需要确认（confirmed 必须为 true）")
        return value


class HistoryItemSerializer(serializers.Serializer):
    """配置历史的一条记录（HistoryItem）。列表与详情共用，详情另外带上 content。

    content_size 是片段的字节数：列表用查询上的注解（LENGTH(content)），单个对象直接按内容计算。
    rolled_back（是否触发过自动回滚）取自失败原因开头的 Agent 错误码。
    """

    id = Int(read_only=True)
    version_no = Int(read_only=True)
    content_hash = Char(read_only=True)
    rules_hash = Char(read_only=True)
    rule_count = Int(read_only=True)
    content_size = serializers.SerializerMethodField()
    status = Char(read_only=True)
    is_current = Bool(read_only=True)
    trigger_type = Char(read_only=True)
    created_by = Int(read_only=True)
    created_by_name = serializers.SerializerMethodField()
    published_at = serializers.DateTimeField(read_only=True, allow_null=True)
    duration_ms = Int(read_only=True, allow_null=True)
    rolled_back = serializers.SerializerMethodField()
    error_message = Char(read_only=True, allow_null=True)
    validation_output = Char(read_only=True, allow_null=True)
    steps = serializers.SerializerMethodField()
    rollback_to_id = Int(read_only=True, allow_null=True)
    created_at = serializers.DateTimeField(read_only=True)

    def get_content_size(self, obj: ConfigHistory) -> int:
        size = getattr(obj, "content_size", None)
        if size is None:
            size = len((obj.content or "").encode("utf-8"))    # 只有没有注解的单个对象会走到这里
        return int(size)

    def get_created_by_name(self, obj: ConfigHistory) -> str | None:
        return (self.context.get("names") or {}).get(obj.created_by)

    def get_rolled_back(self, obj: ConfigHistory) -> bool:
        return is_rolled_back(obj)

    def get_steps(self, obj: ConfigHistory) -> list:
        return list(obj.steps) if isinstance(obj.steps, list) else []


def is_rolled_back(item: ConfigHistory) -> bool:
    """失败原因以 [PUBLISH_FAILED_ROLLED_BACK] 开头：这次发布触发过 Agent 的自动回滚。

    表上没有单独的列，这个标记写在 error_message 的开头（发布与回滚服务负责写）。
    """
    return bool(item.error_message) and item.error_message.startswith(f"[{ROLLED_BACK}]")


def failure_message(code: str, detail: str) -> str:
    """写进 error_message 的失败原因：以 Agent 的错误码开头，供界面判断是否触发过回滚、失败在哪一步。"""
    return f"[{code}] {detail}"


__all__ = [
    "HistoryItemSerializer",
    "PublishSerializer",
    "RollbackSerializer",
    "ValidateSerializer",
    "failure_message",
    "is_rolled_back",
]
