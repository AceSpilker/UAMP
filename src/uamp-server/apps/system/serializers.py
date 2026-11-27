"""系统参数接口的入参校验（PUT configs/）。工作台接口没有入参；出参由服务层直接给出。"""
from __future__ import annotations

from typing import Any

from rest_framework import serializers


class RawJSONField(serializers.Field):
    """原样接收一个 JSON 值（字符串、数字、布尔、数组、对象）。类型与取值范围由 set_configs 逐项校验。"""

    default_error_messages = {"invalid": "必须是合法的 JSON 值"}

    def to_internal_value(self, data: Any) -> Any:
        return data

    def to_representation(self, value: Any) -> Any:
        return value


class ConfigItemSerializer(serializers.Serializer):
    config_key = serializers.CharField(
        max_length=128, trim_whitespace=True,
        error_messages={"required": "缺少 config_key", "blank": "config_key 不能为空"},
    )
    config_value = RawJSONField(allow_null=True, error_messages={"required": "缺少 config_value"})

    def to_internal_value(self, data: Any) -> dict[str, Any]:
        if not isinstance(data, dict):
            raise serializers.ValidationError("每一项必须是 {config_key, config_value} 对象")
        return super().to_internal_value(data)


class ConfigUpdateSerializer(serializers.Serializer):
    """{items: [{config_key, config_value}]}：一次保存若干项，任何一项不合法则整批不保存（后者由 set_configs 判断）。"""

    items = serializers.ListField(
        child=ConfigItemSerializer(), allow_empty=False,
        error_messages={"required": "缺少 items", "not_a_list": "items 必须是数组", "empty": "items 不能为空"},
    )

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        seen: set[str] = set()
        for index, item in enumerate(attrs["items"]):
            if item["config_key"] in seen:
                raise serializers.ValidationError({f"items.{index}.config_key": "同一批里出现了重复的参数"})
            seen.add(item["config_key"])
        return attrs


__all__ = ["ConfigItemSerializer", "ConfigUpdateSerializer", "RawJSONField"]
