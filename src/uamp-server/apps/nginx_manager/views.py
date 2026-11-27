"""Nginx 配置与状态接口：/api/v1/manage/nginx/…

视图只做三件事：声明认证 / 权限点 / 日志动作，调用服务，返回统一响应体。
校验、发布、回滚的操作对象与说明（版本号、结果、耗时、失败原因、是否触发回滚）由服务在执行过程中写好，
失败时在抛错之前写好；预览是只读操作，不记操作日志。
"""
from __future__ import annotations

from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from common.exceptions.errors import param_error
from common.pagination import StandardPagination
from common.permissions import RolePermission
from common.responses.json import ok
from common.utils.logmeta import set_log_meta

from .serializers import PublishSerializer, RollbackSerializer, ValidateSerializer
from .services import (
    build_preview,
    current_version,
    drifted,
    error_log,
    get_history,
    history_detail,
    history_diff,
    history_queryset,
    history_rows,
    live_config,
    nginx_status,
    publish_config,
    reload_config,
    rollback_config,
    validate_config,
)


class _BodyView(APIView):
    """带请求体的 POST 接口：解析请求体 → 调用服务 → 返回统一响应体。子类给出序列化器与处理函数。"""

    permission_classes = [IsAuthenticated, RolePermission]
    log_module = "nginx"
    serializer_class = serializers.Serializer

    def post(self, request):
        serializer = self.serializer_class(data=request.data)
        serializer.is_valid(raise_exception=True)
        return ok(self.handle(request, serializer.validated_data))

    def handle(self, request, data: dict) -> dict:  # pragma: no cover - 由子类实现
        raise NotImplementedError


class _EmptyBody(serializers.Serializer):
    """请求体没有参数：{} 或不传。"""


class StatusView(APIView):
    """运行状态、当前生效版本、待发布变更数、是否漂移。Agent 部分缓存 10 秒。"""

    permission_classes = [IsAuthenticated, RolePermission]
    required_permissions = "nginx:config:view"

    def get(self, request):
        return ok(nginx_status())


class PreviewView(_BodyView):
    """按当前规则生成预览：内容、哈希、规则指纹、变更清单、冲突、连通性预检。不调用 Agent。"""

    required_permissions = "nginx:config:view"
    serializer_class = _EmptyBody

    def handle(self, request, data):
        return build_preview()


class ValidateView(_BodyView):
    """校验：后端整体自检 + Agent 暂存校验。不触碰线上文件，不写发布记录。"""

    required_permissions = "nginx:config:validate"
    log_action = "nginx.validate"
    serializer_class = ValidateSerializer

    def handle(self, request, data):
        return validate_config(data["rules_hash"], request=request)


class PublishView(_BodyView):
    """发布：同步执行，返回版本号与分步结果。"""

    required_permissions = "nginx:config:publish"
    log_action = "nginx.publish"
    serializer_class = PublishSerializer

    def handle(self, request, data):
        return publish_config(data["rules_hash"], request=request)


class RollbackView(_BodyView):
    """回滚到指定版本：只能回滚到成功且非当前的版本。"""

    required_permissions = "nginx:config:rollback"
    log_action = "nginx.rollback"
    serializer_class = RollbackSerializer

    def handle(self, request, data):
        return rollback_config(data["version_id"], request=request)


class CurrentConfigView(APIView):
    """线上生效的片段内容、哈希，以及与当前生效版本是否一致（漂移标记）。"""

    permission_classes = [IsAuthenticated, RolePermission]
    required_permissions = "nginx:config:view"

    def get(self, request):
        current = current_version()
        live = live_config()
        history = None
        if current is not None:
            history = history_detail(current)
            history.pop("content", None)            # 内容在顶层 content 里给，不重复输出
        return ok({
            "history": history,
            "content": current.content if current is not None else None,
            "content_hash": current.content_hash if current is not None else None,
            "live_hash": live["hash"],
            "live_content": live["content"],
            "drifted": drifted(current, reachable=live["reachable"], live_hash=live["hash"],
                               live_content=live["content"]),
            "reachable": live["reachable"],
        })


class ReloadView(_BodyView):
    """重载当前配置（不改变文件）。"""

    required_permissions = "nginx:config:reload"
    log_action = "nginx.reload"
    serializer_class = _EmptyBody

    def handle(self, request, data):
        result = reload_config()
        set_log_meta(request, description="重载 Nginx 配置")
        return result


class ErrorLogView(APIView):
    """错误日志尾部：?lines=200，最大 1000。"""

    permission_classes = [IsAuthenticated, RolePermission]
    required_permissions = "nginx:log:view"

    def get(self, request):
        return ok(error_log(request.query_params.get("lines", 200)))


class ConfigHistoryViewSet(viewsets.ViewSet):
    """配置历史：发布记录（全部尝试）、版本详情、与另一版本按规则粒度对比。"""

    permission_classes = [IsAuthenticated, RolePermission]
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "head", "options"]
    required_permissions = {
        "list": "nginx:config:view",
        "retrieve": "nginx:config:view",
        "diff": "nginx:config:view",
    }

    def initial(self, request, *args, **kwargs):
        # 只读视图：POST / PATCH 这类未提供的方法在权限判断之前就按 405 拒绝
        if request.method.lower() not in self.http_method_names:
            self.http_method_not_allowed(request, *args, **kwargs)
        return super().initial(request, *args, **kwargs)

    def list(self, request, *args, **kwargs):
        paginator = StandardPagination()
        rows = paginator.paginate_queryset(history_queryset(request.query_params), request)
        return paginator.get_paginated_response(history_rows(rows))

    def retrieve(self, request, *args, **kwargs):
        return ok(history_detail(get_history(kwargs["pk"])))

    @action(detail=True, methods=["get"])
    def diff(self, request, *args, **kwargs):
        """与另一版本对比（?against=id）；不传时与当前生效版本比。"""
        raw = str(request.query_params.get("against") or "").strip()
        against_id = None
        if raw:
            try:
                against_id = int(raw)
            except ValueError:
                raise param_error("against", "版本 id 必须是整数") from None
        return ok(history_diff(get_history(kwargs["pk"]), against_id))


__all__ = [
    "ConfigHistoryViewSet",
    "CurrentConfigView",
    "ErrorLogView",
    "PreviewView",
    "PublishView",
    "ReloadView",
    "RollbackView",
    "StatusView",
    "ValidateView",
]
