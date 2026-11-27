"""列表筛选（django-filter）：授权码、使用记录。

时间参数只接受 YYYY-MM-DD HH:mm:ss（北京时间），带 Z 或 +08:00 的写法返回字段级参数错误；
实时状态（已过期、已达上限等）不落库，筛选时按同样的判定顺序换算成查询条件下推到数据库。
"""
from __future__ import annotations

import datetime

import django_filters
from django.db.models import Q, QuerySet
from django.utils import timezone

from common.exceptions.errors import param_error

from .models import AuthCode, AuthCodeUsage
from .services.authz import EFFECTIVE_STATUSES, status_conditions
from .services.code import normalize
from .services.usage import RESULT_FAILED, RESULT_SUCCESS

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def parse_time(value: str, field: str) -> datetime.datetime:
    """筛选参数里的时间：只接受北京时间字符串，格式不对时报在对应的字段上。"""
    try:
        return datetime.datetime.strptime(str(value).strip(), DATETIME_FORMAT)
    except (TypeError, ValueError):
        raise param_error(field, "时间格式须为 YYYY-MM-DD HH:mm:ss") from None


def hint_part(keyword: str) -> str:
    """按掩码搜索：输入可能带展示用的星号与连字符（如 ABCDE-*****），只保留字母与数字。"""
    return normalize(keyword)[:8]


class AuthCodeFilter(django_filters.FilterSet):
    """授权码列表：keyword（名称 / 掩码）、status（实时状态）、start_time / end_time（创建时间）、ordering。"""

    keyword = django_filters.CharFilter(method="filter_keyword")
    status = django_filters.CharFilter(method="filter_status")
    start_time = django_filters.CharFilter(method="filter_start_time")
    end_time = django_filters.CharFilter(method="filter_end_time")
    ordering = django_filters.OrderingFilter(
        fields=(
            ("created_at", "created_at"),
            ("expire_at", "expire_at"),
            ("start_at", "start_at"),
            ("name", "name"),
            ("usage_count", "usage_count"),
            ("code_hint", "code_hint"),
        ),
    )

    class Meta:
        model = AuthCode
        fields = []

    def filter_keyword(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        keyword = (value or "").strip()
        if not keyword:
            return queryset
        return queryset.filter(Q(name__icontains=keyword) | Q(code_hint__icontains=hint_part(keyword)))

    def filter_status(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        status = (value or "").strip().lower()
        if not status:
            return queryset
        if status not in EFFECTIVE_STATUSES:
            raise param_error("status", "状态取值：" + "、".join(EFFECTIVE_STATUSES))
        return queryset.filter(status_conditions(timezone.now())[status])

    def filter_start_time(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        if not value:
            return queryset
        return queryset.filter(created_at__gte=parse_time(value, "start_time"))

    def filter_end_time(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        if not value:
            return queryset
        return queryset.filter(created_at__lte=parse_time(value, "end_time"))


class AuthUsageFilter(django_filters.FilterSet):
    """使用记录：start_time / end_time、result、reason、code_id、ip、keyword（掩码 / IP / 设备 / 授权码名称）。"""

    start_time = django_filters.CharFilter(method="filter_start_time")
    end_time = django_filters.CharFilter(method="filter_end_time")
    result = django_filters.CharFilter(method="filter_result")
    reason = django_filters.CharFilter(method="filter_reason")
    code_id = django_filters.CharFilter(method="filter_code_id")
    ip = django_filters.CharFilter(method="filter_ip")
    keyword = django_filters.CharFilter(method="filter_keyword")
    ordering = django_filters.OrderingFilter(fields=(("created_at", "created_at"), ("id", "id")))

    class Meta:
        model = AuthCodeUsage
        fields = []

    def filter_start_time(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        if not value:
            return queryset
        return queryset.filter(created_at__gte=parse_time(value, "start_time"))

    def filter_end_time(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        if not value:
            return queryset
        return queryset.filter(created_at__lte=parse_time(value, "end_time"))

    def filter_result(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        result = (value or "").strip().lower()
        if not result:
            return queryset
        if result not in (RESULT_SUCCESS, RESULT_FAILED):
            raise param_error("result", "结果取值：success / failed")
        return queryset.filter(result=result)

    def filter_reason(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        reason = (value or "").strip()
        if not reason:
            return queryset
        if not reason.isdigit():
            raise param_error("reason", "失败原因须是业务错误码，如 20001")
        return queryset.filter(reason=reason)

    def filter_code_id(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        if value in (None, ""):
            return queryset
        try:
            code_id = int(value)
        except (TypeError, ValueError):
            raise param_error("code_id", "授权码 id 必须是整数") from None
        return queryset.filter(code_id=code_id)

    def filter_ip(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        ip = (value or "").strip()
        return queryset.filter(ip=ip) if ip else queryset

    def filter_keyword(self, queryset: QuerySet, name: str, value: str) -> QuerySet:
        keyword = (value or "").strip()
        if not keyword:
            return queryset
        return queryset.filter(
            Q(code_hint__icontains=hint_part(keyword))
            | Q(ip__icontains=keyword)
            | Q(device__icontains=keyword)
            | Q(user_agent__icontains=keyword)
            | Q(code__name__icontains=keyword)
        )
