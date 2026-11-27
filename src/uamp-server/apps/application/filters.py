"""应用列表筛选：keyword（编码 / 名称）、group_id、is_active、health_status、config_status（主规则的同步状态）。"""
from __future__ import annotations

import django_filters
from django.db.models import Q

from .models import Application


class ApplicationFilter(django_filters.FilterSet):
    keyword = django_filters.CharFilter(method="filter_keyword")
    group_id = django_filters.NumberFilter(field_name="group_id")
    is_active = django_filters.BooleanFilter(field_name="is_active")
    health_status = django_filters.CharFilter(field_name="health_status")
    config_status = django_filters.CharFilter(method="filter_config_status")

    class Meta:
        model = Application
        fields = ["group_id", "is_active", "health_status"]

    def filter_keyword(self, queryset, name, value):
        text = (value or "").strip()
        if not text:
            return queryset
        return queryset.filter(Q(code__icontains=text) | Q(name__icontains=text))

    def filter_config_status(self, queryset, name, value):
        # 取主规则的同步状态；没有主规则的应用在任何取值下都不出现。已删除的规则不算（它仍带着主规则标记）
        return queryset.filter(rules__is_primary=True, rules__is_deleted=False, rules__config_status=value).distinct()
