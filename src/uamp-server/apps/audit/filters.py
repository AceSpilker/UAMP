"""列表筛选（django-filter）：声明"查询参数 → 过滤条件"的对应关系。时间范围与它们的必填规则在服务层处理。"""
from __future__ import annotations

import django_filters
from django.db.models import Q

from .models import AccessLog, OperationLog

ACCESS_LOG_RESULTS = ("allow", "unauthorized", "forbidden", "error")


class AccessLogFilterSet(django_filters.FilterSet):
    """访问日志：application_id、session_id、ip、status_code、method 精确匹配，path 前缀匹配，result 精确匹配。

    path 的前缀匹配必须显式声明：django-filter 对非 exact 的 lookup 生成的过滤名是 `path__startswith`，
    而接口的查询参数是 `path`（与文档和查询序列化器一致），不声明就永远筛不上。
    """

    path = django_filters.CharFilter(field_name="path", lookup_expr="startswith")

    class Meta:
        model = AccessLog
        fields = {
            "application_id": ["exact"],
            "session_id": ["exact"],
            "ip": ["exact"],
            "status_code": ["exact"],
            "method": ["exact"],
            "result": ["exact"],
        }


class OperationLogFilterSet(django_filters.FilterSet):
    """操作日志：admin_id、module、action、result 精确匹配；keyword 在用户名、说明、路径里模糊匹配。"""

    keyword = django_filters.CharFilter(method="filter_keyword")

    class Meta:
        model = OperationLog
        fields = {"admin_id": ["exact"], "module": ["exact"], "action": ["exact"], "result": ["exact"]}

    def filter_keyword(self, queryset, name, value):
        return queryset.filter(
            Q(username__icontains=value) | Q(description__icontains=value) | Q(path__icontains=value)
        )
