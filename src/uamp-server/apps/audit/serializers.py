"""审计接口的序列化器：操作日志（列表 / 详情）、访问日志（列表与查询参数）。

查询参数先用序列化器校验（不合法 → 10001 字段级错误），再把校验后的数据交给服务层组织查询。
时间入参只接受北京时间 YYYY-MM-DD HH:mm:ss。
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from rest_framework import serializers

from common.exceptions.errors import BizError, param_error
from common.utils.time import parse_dt

from .filters import ACCESS_LOG_RESULTS
from .models import AccessLog, OperationLog
from .services.shipper import MAX_RANGE

OPERATION_RESULTS = ("success", "failed")
TIME_MESSAGE = "时间格式须为 YYYY-MM-DD HH:mm:ss"
TIME_ERROR_MESSAGES = {"blank": "不能传空字符串：不需要筛选时请不要带这个参数", "max_length": "时间格式不正确"}


def _time_field() -> serializers.CharField:
    return serializers.CharField(required=False, allow_null=True, max_length=32, error_messages=TIME_ERROR_MESSAGES)


def _id_field(message: str) -> serializers.IntegerField:
    return serializers.IntegerField(required=False, allow_null=True, min_value=1, error_messages={"invalid": message})


def _choice_field(choices: tuple[str, ...], message: str) -> serializers.ChoiceField:
    return serializers.ChoiceField(
        required=False, allow_null=True, choices=choices, error_messages={"invalid_choice": message}
    )


def _parse_time(value: str, field: str) -> datetime:
    try:
        return parse_dt(value)
    except BizError:
        raise param_error(field, TIME_MESSAGE) from None


def validated_query(serializer_class: type[serializers.Serializer], request: Any) -> dict[str, Any]:
    """校验 URL 查询参数并返回校验后的数据（时间已解析、枚举已规范化）。"""
    serializer = serializer_class(data=dict(request.query_params.items()))
    serializer.is_valid(raise_exception=True)
    return dict(serializer.validated_data)


# ------------------------------------------------------------------ 访问日志
class AccessLogQuerySerializer(serializers.Serializer):
    """访问日志的查询参数。

    时间范围必填其一：start_time + end_time（跨度不超过 90 天），或 recent_hours（1–720）。
    数据库是共享实例、缓冲池不大，不带时间范围的查询会被拒绝。
    """

    start_time = _time_field()
    end_time = _time_field()
    recent_hours = serializers.IntegerField(
        required=False, allow_null=True, min_value=1, max_value=720,
        error_messages={
            "invalid": "最近小时数必须是整数",
            "min_value": "最近小时数在 1 到 720 之间",
            "max_value": "最近小时数在 1 到 720 之间",
        },
    )
    application_id = _id_field("应用 id 必须是整数")
    session_id = _id_field("会话 id 必须是整数")
    ip = serializers.CharField(required=False, allow_null=True, max_length=64)
    status_code = serializers.IntegerField(
        required=False, allow_null=True, min_value=100, max_value=599,
        error_messages={
            "invalid": "状态码必须是整数",
            "min_value": "状态码在 100 到 599 之间",
            "max_value": "状态码在 100 到 599 之间",
        },
    )
    method = serializers.CharField(required=False, allow_null=True, max_length=10)
    path = serializers.CharField(required=False, allow_null=True, max_length=2048)
    result = _choice_field(ACCESS_LOG_RESULTS, "访问结果取值不合法")
    ordering = _choice_field(("request_time", "-request_time"), "排序只能是 request_time 或 -request_time")

    def validate_start_time(self, value: str) -> datetime:
        return _parse_time(value, "start_time")

    def validate_end_time(self, value: str) -> datetime:
        return _parse_time(value, "end_time")

    def validate_method(self, value: str) -> str:
        return value.strip().upper()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        start, end = attrs.get("start_time"), attrs.get("end_time")
        if start is not None or end is not None:
            if start is None or end is None:
                raise serializers.ValidationError({"time_range": "start_time 与 end_time 必须同时提供"})
            if start >= end:
                raise serializers.ValidationError({"end_time": "结束时间必须晚于开始时间"})
            if end - start > MAX_RANGE:
                raise serializers.ValidationError({"end_time": "时间跨度不能超过 90 天，请缩小范围"})
        elif attrs.get("recent_hours") is None:
            raise serializers.ValidationError(
                {"time_range": "查询访问日志必须带时间范围：start_time 与 end_time，或 recent_hours（1–720）"}
            )
        return attrs


class AccessLogSerializer(serializers.ModelSerializer):
    """访问日志列表项（与导出的 CSV 列一致）。"""

    class Meta:
        model = AccessLog
        fields = [
            "id", "request_time", "session_id", "code_id", "application_id", "app_code", "method", "path",
            "status_code", "request_ms", "ip", "user_agent", "result",
        ]


# ------------------------------------------------------------------ 操作日志
class OperationLogQuerySerializer(serializers.Serializer):
    """操作日志的查询参数。时间范围可以不给：都不给时默认最近 30 天。"""

    start_time = _time_field()
    end_time = _time_field()
    admin_id = _id_field("管理员 id 必须是整数")
    module = serializers.CharField(required=False, allow_null=True, max_length=32)
    action = serializers.CharField(required=False, allow_null=True, max_length=64)
    result = _choice_field(OPERATION_RESULTS, "结果只能是 success 或 failed")
    keyword = serializers.CharField(required=False, allow_null=True, max_length=256)
    ordering = _choice_field(("created_at", "-created_at"), "排序只能是 created_at 或 -created_at")

    def validate_start_time(self, value: str) -> datetime:
        return _parse_time(value, "start_time")

    def validate_end_time(self, value: str) -> datetime:
        return _parse_time(value, "end_time")

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        start, end = attrs.get("start_time"), attrs.get("end_time")
        if start is not None and end is not None and start >= end:
            raise serializers.ValidationError({"end_time": "结束时间必须晚于开始时间"})
        return attrs


class OperationLogSerializer(serializers.ModelSerializer):
    """操作日志列表项：不带请求参数（详情里才给）。"""

    class Meta:
        model = OperationLog
        fields = [
            "id", "created_at", "admin_id", "username", "module", "action", "target_type", "target_id", "description",
            "method", "path", "result", "status_code", "error_message", "ip", "duration_ms", "trace_id",
        ]


class OperationLogDetailSerializer(OperationLogSerializer):
    """操作日志详情：多了脱敏后的请求参数（JSON 已解析，解析不了时原样返回字符串）。"""

    params = serializers.SerializerMethodField()

    class Meta(OperationLogSerializer.Meta):
        fields = [*OperationLogSerializer.Meta.fields, "params"]

    def get_params(self, obj: OperationLog) -> Any:
        return parse_params(obj.params)


def parse_params(text: str | None) -> Any:
    if not text:
        return None
    try:
        return json.loads(text)
    except ValueError:
        return text


__all__ = [
    "AccessLogQuerySerializer",
    "AccessLogSerializer",
    "OperationLogDetailSerializer",
    "OperationLogQuerySerializer",
    "OperationLogSerializer",
    "parse_params",
    "validated_query",
]
