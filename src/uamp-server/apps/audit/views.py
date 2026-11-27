"""审计接口：操作日志的列表与详情（只读）。访问日志的接口在 apps.monitor.views。"""
from __future__ import annotations

from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.services import filter_operation_logs, get_operation_log
from common.authentication import AdminSessionAuthentication
from common.pagination import paginate
from common.permissions import RolePermission
from common.responses.json import ok

from .serializers import (
    OperationLogDetailSerializer,
    OperationLogQuerySerializer,
    OperationLogSerializer,
    validated_query,
)


class BaseView(APIView):
    """管理接口的默认声明：后台会话认证 + 角色权限点（权限点由各视图的 required_permissions 给出）。"""

    authentication_classes = [AdminSessionAuthentication]
    permission_classes = [IsAuthenticated, RolePermission]


class OperationLogListView(BaseView):
    """GET /api/v1/manage/logs/operations/"""

    required_permissions = "audit:operation-log:list"

    def get(self, request):
        query = validated_query(OperationLogQuerySerializer, request)
        return paginate(request, filter_operation_logs(query), serializer=OperationLogSerializer)


class OperationLogDetailView(BaseView):
    """GET /api/v1/manage/logs/operations/{id}/：多了脱敏后的请求参数。"""

    required_permissions = "audit:operation-log:list"

    def get(self, request, pk: int):
        return ok(OperationLogDetailSerializer(get_operation_log(pk)).data)


__all__ = ["BaseView", "OperationLogDetailView", "OperationLogListView"]
