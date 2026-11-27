"""代理规则列表筛选：application_id、is_active、config_status、keyword（名称 / 访问路径 / 目标地址）。"""
from __future__ import annotations

import django_filters
from django.db.models import Q

from .models import ProxyRule


class ProxyRuleFilter(django_filters.FilterSet):
    application_id = django_filters.NumberFilter(field_name="application_id")
    is_active = django_filters.BooleanFilter(field_name="is_active")
    config_status = django_filters.CharFilter(field_name="config_status")
    keyword = django_filters.CharFilter(method="filter_keyword")

    class Meta:
        model = ProxyRule
        fields = ["application_id", "is_active", "config_status"]

    def filter_keyword(self, queryset, name, value):
        text = (value or "").strip()
        if not text:
            return queryset
        return queryset.filter(
            Q(name__icontains=text) | Q(access_path__icontains=text) | Q(target_host__icontains=text),
        )
