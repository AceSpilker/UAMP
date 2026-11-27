"""健康检查记录的筛选（django-filter）：status 精确匹配。时间范围在服务层处理。"""
from __future__ import annotations

import django_filters

from .models import HealthCheck

HEALTH_STATUSES = ("healthy", "unhealthy")


class HealthRecordFilterSet(django_filters.FilterSet):
    class Meta:
        model = HealthCheck
        fields = {"status": ["exact"]}
