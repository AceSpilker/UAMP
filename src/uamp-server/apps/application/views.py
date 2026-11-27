"""应用接口：/api/v1/manage/apps/…"""
from __future__ import annotations

from django.http import Http404
from django.utils import timezone
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.filters import OrderingFilter
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated

from common.exceptions.errors import param_error
from common.pagination import StandardPagination
from common.permissions import RolePermission
from common.responses.json import ok
from common.utils.logmeta import set_log_meta

from .filters import ApplicationFilter
from .models import Application
from .serializers import ApplicationInputSerializer, app_data, apps_data, rules_data
from .services import (
    app_code_stats,
    build_upload,
    check_health,
    create_app,
    delete_app,
    disable_app,
    enable_app,
    icon_state,
    probe_app_icon,
    update_app,
)

PROBE_LABELS = {
    "ok": "已更新",
    "unchanged": "没有变化",
    "not_found": "没找到图标",
    "invalid": "类型或内容不合法",
    "unreachable": "连接失败或超时",
}


def _get_app(pk) -> Application:
    app = Application.objects.filter(pk=pk).first()
    if app is None:
        raise Http404
    return app


class ApplicationViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RolePermission]
    filterset_class = ApplicationFilter
    ordering_fields = ("sort", "id", "code", "name", "health_status", "created_at", "updated_at")
    ordering = ("sort", "id")
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "put", "delete", "head", "options"]     # 更新只有整体替换（PUT），不提供 PATCH
    required_permissions = {
        "list": "app:application:list",
        "create": "app:application:create",
        "retrieve": "app:application:view",
        "update": "app:application:update",
        "destroy": "app:application:delete",
        "enable": "app:application:enable",
        "disable": "app:application:enable",
        "check_health": "monitor:health:check",
        "icon_probe": "app:application:update",
        "icon_upload": "app:application:update",
    }
    log_module = "app"
    log_action = {
        "create": "app.create",
        "update": "app.update",
        "destroy": "app.delete",
        "enable": "app.enable",
        "disable": "app.disable",
        "icon_probe": "app.icon.probe",
        "icon_upload": "app.icon.upload",
    }

    def initial(self, request, *args, **kwargs):
        # PATCH 这类未提供的方法在权限判断之前就按 405 拒绝，而不是落到"无操作权限"的 403
        if request.method.lower() not in self.http_method_names:
            self.http_method_not_allowed(request, *args, **kwargs)
        return super().initial(request, *args, **kwargs)

    def list(self, request, *args, **kwargs):
        queryset = Application.objects.order_by(*self.ordering)
        queryset = DjangoFilterBackend().filter_queryset(request, queryset, self)
        queryset = OrderingFilter().filter_queryset(request, queryset, self)
        paginator = StandardPagination()
        rows = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(apps_data(rows))

    def create(self, request, *args, **kwargs):
        serializer = ApplicationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        result = create_app(serializer.validated_data)
        app, rule = result["app"], result["rule"]
        set_log_meta(request, target_type="app", target_id=app.pk,
                     description=f"新增应用 {app.code} {app.name}（{rule.access_path} → {rule.target}）")
        return ok({**app_data(app), "precheck": result["precheck"]})

    def retrieve(self, request, *args, **kwargs):
        app = _get_app(kwargs["pk"])
        return ok({**app_data(app), "rules": rules_data(app), **app_code_stats(app.pk)})

    def update(self, request, *args, **kwargs):
        app = _get_app(kwargs["pk"])
        serializer = ApplicationInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        app = update_app(app, serializer.validated_data)["app"]
        set_log_meta(request, target_type="app", target_id=app.pk, description=f"编辑应用 {app.code} {app.name}")
        return ok(app_data(app))

    def destroy(self, request, *args, **kwargs):
        app = _get_app(kwargs["pk"])
        set_log_meta(request, target_type="app", target_id=app.pk, description=f"删除应用 {app.code} {app.name}")
        delete_app(app)
        return ok(None)

    @action(detail=True, methods=["post"])
    def enable(self, request, *args, **kwargs):
        app = enable_app(_get_app(kwargs["pk"]))
        set_log_meta(request, target_type="app", target_id=app.pk, description=f"启用应用 {app.code}")
        return ok(app_data(app))

    @action(detail=True, methods=["post"])
    def disable(self, request, *args, **kwargs):
        app = disable_app(_get_app(kwargs["pk"]))
        set_log_meta(request, target_type="app", target_id=app.pk, description=f"停用应用 {app.code}")
        return ok(app_data(app))

    @action(detail=True, methods=["post"], url_path="check-health")
    def check_health(self, request, *args, **kwargs):
        app = _get_app(kwargs["pk"])
        result = check_health(app.pk)
        set_log_meta(request, target_type="app", target_id=app.pk,
                     description=f"立即检查 {app.code}：{result.get('status')}")
        return ok(result)

    @action(detail=True, methods=["post"], url_path="icon/probe")
    def icon_probe(self, request, *args, **kwargs):
        """立即探测一次图标。探测不到返回 200 与失败状态（not_found / invalid / unreachable），不算接口错误。"""
        app = _get_app(kwargs["pk"])
        result = probe_app_icon(app)
        label = PROBE_LABELS.get(result["status"], result["status"])
        detail = f"：{result['error']}" if result.get("error") else ""
        set_log_meta(request, target_type="app", target_id=app.pk, description=f"探测图标 {app.code}：{label}{detail}")
        return ok(icon_state(app))

    @action(detail=True, methods=["post"], url_path="icon/upload", parser_classes=[MultiPartParser, FormParser])
    def icon_upload(self, request, *args, **kwargs):
        """上传图标（multipart，字段名 file）。转存后来源记为 manual，不参与每天的自动更新。"""
        app = _get_app(kwargs["pk"])
        uploaded = request.FILES.get("file")
        if uploaded is None:
            raise param_error("file", "请选择要上传的图片")
        data_url, digest = build_upload(uploaded)
        app.icon, app.icon_source, app.icon_source_url = data_url, "manual", None
        app.icon_hash, app.icon_checked_at, app.icon_status, app.icon_error = digest, timezone.now(), "ok", None
        app.save(update_fields=["icon", "icon_source", "icon_source_url", "icon_hash", "icon_checked_at", "icon_status",
                                "icon_error"])
        set_log_meta(request, target_type="app", target_id=app.pk, description=f"上传图标 {app.code}")
        return ok({
            "icon": app.icon, "icon_source": app.icon_source, "icon_hash": app.icon_hash,
            "icon_checked_at": app.icon_checked_at, "icon_status": app.icon_status, "icon_error": app.icon_error,
        })
