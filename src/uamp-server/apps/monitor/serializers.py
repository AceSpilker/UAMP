"""监控接口的序列化器：健康检查记录的查询参数与出参。

访问日志的序列化器在 apps.audit.serializers（access_log 表属于 audit）。健康汇总的数据由服务层直接给出。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from rest_framework import serializers

from common.exceptions.errors import BizError, param_error
from common.utils.time import parse_dt

from .filters import HEALTH_STATUSES
from .models import HealthCheck

TIME_MESSAGE = "时间格式须为 YYYY-MM-DD HH:mm:ss"
TIME_ERROR_MESSAGES = {"blank": "不能传空字符串：不需要筛选时请不要带这个参数", "max_length": "时间格式不正确"}


def _time_field() -> serializers.CharField:
    return serializers.CharField(required=False, allow_null=True, max_length=32, error_messages=TIME_ERROR_MESSAGES)


class HealthRecordQuerySerializer(serializers.Serializer):
    """检查记录的筛选：status、start_time / end_time（北京时间，闭区间）。

    时间范围不是必填：单个应用的记录走联合索引 (application_id, checked_at)。
    """

    status = serializers.ChoiceField(
        required=False, allow_null=True, choices=HEALTH_STATUSES,
        error_messages={"invalid_choice": "状态只能是 healthy 或 unhealthy"},
    )
    start_time = _time_field()
    end_time = _time_field()

    def validate_start_time(self, value: str) -> datetime:
        try:
            return parse_dt(value)
        except BizError:
            raise param_error("start_time", TIME_MESSAGE) from None

    def validate_end_time(self, value: str) -> datetime:
        try:
            return parse_dt(value)
        except BizError:
            raise param_error("end_time", TIME_MESSAGE) from None

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        start, end = attrs.get("start_time"), attrs.get("end_time")
        if start is not None and end is not None and start >= end:
            raise serializers.ValidationError({"end_time": "结束时间必须晚于开始时间"})
        return attrs


class HealthRecordSerializer(serializers.ModelSerializer):
    """HealthRecord = {id, application_id, status, http_status, latency_ms, error, checked_at}"""

    class Meta:
        model = HealthCheck
        fields = ["id", "application_id", "status", "http_status", "latency_ms", "error", "checked_at"]


__all__ = ["HealthRecordQuerySerializer", "HealthRecordSerializer"]
