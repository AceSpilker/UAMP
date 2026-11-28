"""监控接口：应用健康汇总、单个应用的检查记录、Nginx 状态、访问日志列表与导出。"""
from __future__ import annotations

from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.audit.serializers import AccessLogQuerySerializer, AccessLogSerializer, validated_query
from apps.audit.services import filter_access_logs
from common.authentication import AdminSessionAuthentication
from common.exceptions.errors import NOT_FOUND, BizError
from common.pagination import paginate
from common.permissions import RolePermission
from common.responses.json import ok

from .serializers import HealthRecordQuerySerializer, HealthRecordSerializer
from .services import apps_health, export_access_logs_xlsx, nginx_status
from .services.health import filter_health_records, load_app


class BaseView(APIView):
    """管理接口的默认声明：后台会话认证 + 角色权限点（权限点由各视图的 required_permissions 给出）。"""

    authentication_classes = [AdminSessionAuthentication]
    permission_classes = [IsAuthenticated, RolePermission]


class AppsHealthView(BaseView):
    """GET /api/v1/manage/monitor/apps/health/：force_refresh=true 时跳过 10 秒缓存。"""

    required_permissions = "monitor:health:view"

    def get(self, request):
        force = str(request.query_params.get("force_refresh") or "").strip().lower() in ("1", "true", "yes", "on")
        return ok(apps_health(force_refresh=force))


class AppHealthRecordsView(BaseView):
    """GET /api/v1/manage/monitor/apps/{id}/health-records/"""

    required_permissions = "monitor:health:view"

    def get(self, request, app_id: int):
        if load_app(app_id) is None:
            raise BizError(NOT_FOUND) from None
        query = validated_query(HealthRecordQuerySerializer, request)
        return paginate(request, filter_health_records(app_id, query), serializer=HealthRecordSerializer)


class NginxStatusView(BaseView):
    """GET /api/v1/manage/monitor/nginx/：NginxStatus（契约第 8 节），跳过 Agent 状态的缓存。"""

    required_permissions = "monitor:nginx:view"

    def get(self, request):
        return ok(nginx_status(force=True))


class AccessLogListView(BaseView):
    """GET /api/v1/manage/logs/access/：必须带时间范围，始终分页。"""

    required_permissions = "monitor:access-log:list"

    def get(self, request):
        query = validated_query(AccessLogQuerySerializer, request)
        return paginate(request, filter_access_logs(query), serializer=AccessLogSerializer)


class AccessLogExportView(BaseView):
    """GET /api/v1/manage/logs/access/export/：CSV 文件流，最多 10 万行。"""

    required_permissions = "monitor:access-log:export"

    def get(self, request):
        query = validated_query(AccessLogQuerySerializer, request)
        return export_access_logs_xlsx(query)


__all__ = [
    "AccessLogExportView",
    "AccessLogListView",
    "AppHealthRecordsView",
    "AppsHealthView",
    "BaseView",
    "NginxStatusView",
]
