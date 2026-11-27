"""管理员认证（/api/v1/admin/auth/）与管理员、角色（/api/v1/manage/）的接口。

视图只做三件事：声明认证 / 权限点 / 日志动作 → 调用服务 → 返回 ok(data)。
登录、登出、改密之外的管理操作由操作日志中间件在响应后自动记录（动作名取自 log_action）。
"""
from __future__ import annotations

from typing import Any

from django.db.models import Q, QuerySet
from django.http import HttpRequest, JsonResponse
from django.middleware.csrf import get_token
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.request import Request
from rest_framework.views import APIView

from common.authentication import AnonymousCsrfAuthentication
from common.pagination import StandardPagination
from common.permissions import RolePermission, permission_catalog
from common.responses.json import ok
from common.throttling import LoginRateThrottle
from common.utils.logmeta import set_log_meta

from .models import Admin, Role
from .serializers import (
    AdminCreateSerializer,
    AdminListQuerySerializer,
    AdminProfileSerializer,
    AdminSerializer,
    AdminUpdateSerializer,
    LoginSerializer,
    PasswordChangeSerializer,
    ResetPasswordSerializer,
    RoleCreateSerializer,
    RoleSerializer,
    RoleUpdateSerializer,
)
from .services import auth as auth_service
from .services import (
    create_admin,
    create_role,
    delete_role,
    disable_admin,
    enable_admin,
    reset_password,
    role_admin_counts,
    update_admin,
    update_role,
)

TARGET_ADMIN = "admin"
TARGET_ROLE = "role"


def _http_request(request: Request) -> HttpRequest:
    return request._request


def _log(request: Request, target_type: str, target_id: Any, description: str) -> None:
    """操作日志的对象与说明，由操作日志中间件在响应后落库。"""
    set_log_meta(
        request,
        target_type=target_type,
        target_id=str(target_id) if target_id is not None else None,
        description=description,
    )


# ================================================================== 管理员认证 /api/v1/admin/auth/
class CsrfView(APIView):
    """GET csrf/（匿名）：下发 csrftoken Cookie，登录页加载时调用。"""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> JsonResponse:
        get_token(_http_request(request))      # 生成或复用令牌；响应时由 CSRF 中间件写进 Set-Cookie
        return ok(None)


class LoginView(APIView):
    """POST login/（匿名）：{username, password} → AdminProfile。非安全方法要求 CSRF 令牌与平台 Origin。"""

    authentication_classes = [AnonymousCsrfAuthentication]
    permission_classes = [AllowAny]
    throttle_classes = [LoginRateThrottle]

    def post(self, request: Request) -> JsonResponse:
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admin = auth_service.login(request, **serializer.validated_data)
        return ok(AdminProfileSerializer(auth_service.profile(admin)).data)


class LogoutView(APIView):
    """POST logout/：登出，会话立即失效。"""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request) -> JsonResponse:
        auth_service.logout(request)          # 登出的日志由登录服务自己写，视图上不声明 log_action
        return ok(None)


class MeView(APIView):
    """GET me/：当前管理员 → AdminProfile。"""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request) -> JsonResponse:
        return ok(AdminProfileSerializer(auth_service.profile(request.user)).data)


class PasswordView(APIView):
    """PUT password/：{old_password, new_password}。成功后其他会话失效，当前会话保持登录。"""

    permission_classes = [IsAuthenticated]
    log_module = "system"
    log_action = "admin.change_password"      # 入参里的两个密码字段都会被脱敏丢弃

    def put(self, request: Request) -> JsonResponse:
        serializer = PasswordChangeSerializer(data=request.data, context={"user": request.user})
        serializer.is_valid(raise_exception=True)
        auth_service.change_password(
            request.user,
            serializer.validated_data["old_password"],
            serializer.validated_data["new_password"],
            request=request,
        )
        _log(request, TARGET_ADMIN, request.user.pk, "修改密码")
        return ok(None)


# ================================================================== 管理员 /api/v1/manage/admins/
class AdminViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """管理员管理。管理员不提供删除（只能停用），也不提供 PATCH（编辑是整体替换语义）。"""

    queryset = Admin.objects.all()
    serializer_class = AdminSerializer
    pagination_class = StandardPagination
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "put", "head", "options"]
    permission_classes = [IsAuthenticated, RolePermission]
    required_permissions = {
        "list": "system:admin:list",
        "retrieve": "system:admin:list",
        "create": "system:admin:create",
        "update": "system:admin:update",
        "enable": "system:admin:enable",
        "disable": "system:admin:enable",
        "reset_password": "system:admin:reset-password",
    }
    log_module = "system"
    log_action = {
        "create": "admin.create",
        "update": "admin.update",
        "enable": "admin.enable",
        "disable": "admin.disable",
        "reset_password": "admin.reset_password",
    }
    log_mask_fields = ("password",)

    def get_queryset(self) -> QuerySet[Admin]:
        query = AdminListQuerySerializer(data=self.request.query_params.dict())
        query.is_valid(raise_exception=True)
        data = query.validated_data
        queryset = Admin.objects.all().prefetch_related("role_links__role")    # 列表的角色一次取齐
        keyword = (data.get("keyword") or "").strip()
        if keyword:
            queryset = queryset.filter(Q(username__icontains=keyword) | Q(display_name__icontains=keyword))
        if data.get("is_active") is not None:
            queryset = queryset.filter(is_active=data["is_active"])
        return queryset.order_by(data.get("ordering") or "-id")

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        """详情与列表同构（统一响应体）：DRF 默认的 retrieve 返回裸序列化数据。"""
        return ok(AdminSerializer(self.get_object(), context=self.get_serializer_context()).data)

    def create(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        serializer = AdminCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admin = create_admin(**serializer.validated_data)
        _log(request, TARGET_ADMIN, admin.pk, f"新增管理员 {admin.username}")
        return ok(AdminSerializer(admin, context=self.get_serializer_context()).data)

    def update(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        admin = self.get_object()
        serializer = AdminUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        admin = update_admin(admin, **serializer.validated_data)
        _log(request, TARGET_ADMIN, admin.pk, f"编辑管理员 {admin.username}")
        return ok(AdminSerializer(admin, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def enable(self, request: Request, pk: str | None = None) -> JsonResponse:
        admin = enable_admin(self.get_object(), actor_id=request.user.pk)
        _log(request, TARGET_ADMIN, admin.pk, f"启用管理员 {admin.username}")
        return ok(AdminSerializer(admin, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"])
    def disable(self, request: Request, pk: str | None = None) -> JsonResponse:
        """停用：该管理员的会话立即失效。"""
        admin = disable_admin(self.get_object(), actor_id=request.user.pk)
        _log(request, TARGET_ADMIN, admin.pk, f"停用管理员 {admin.username}，会话已全部失效")
        return ok(AdminSerializer(admin, context=self.get_serializer_context()).data)

    @action(detail=True, methods=["post"], url_path="reset-password")
    def reset_password(self, request: Request, pk: str | None = None) -> JsonResponse:
        """重置密码：{new_password}。该管理员的会话立即失效，他需要用新密码重新登录。"""
        admin = self.get_object()
        serializer = ResetPasswordSerializer(data=request.data, context={"admin": admin})
        serializer.is_valid(raise_exception=True)
        reset_password(admin.pk, serializer.validated_data["new_password"])
        _log(request, TARGET_ADMIN, admin.pk, f"重置管理员 {admin.username} 的密码，会话已全部失效")
        return ok(None)


# ================================================================== 角色 /api/v1/manage/roles/
class RoleViewSet(viewsets.ModelViewSet):
    """角色管理。角色数量有限，列表不分页；不提供 PATCH。"""

    queryset = Role.objects.all()
    serializer_class = RoleSerializer
    pagination_class = None
    lookup_value_regex = r"\d+"             # roles/permissions/ 不会被当成 id
    http_method_names = ["get", "post", "put", "delete", "head", "options"]
    permission_classes = [IsAuthenticated, RolePermission]
    required_permissions = {
        "list": "system:role:list",
        "retrieve": "system:role:list",
        "create": "system:role:create",
        "update": "system:role:update",
        "destroy": "system:role:delete",
        "permissions": "system:role:list",
    }
    log_module = "system"
    log_action = {"create": "role.create", "update": "role.update", "destroy": "role.delete"}

    def _context(self, roles: list[Role]) -> dict:
        counts = role_admin_counts([role.pk for role in roles])
        return {**self.get_serializer_context(), "admin_counts": counts}

    def _data(self, role: Role) -> dict:
        return RoleSerializer(role, context=self._context([role])).data

    def list(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        roles = list(self.get_queryset())
        return ok(RoleSerializer(roles, many=True, context=self._context(roles)).data)

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        """详情（统一响应体）：DRF 默认的 retrieve 返回裸序列化数据。"""
        return ok(self._data(self.get_object()))

    def create(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        serializer = RoleCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = create_role(serializer.validated_data)
        _log(request, TARGET_ROLE, role.pk, f"新增角色 {role.code}（{role.name}）")
        return ok(self._data(role))

    def update(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        """编辑角色（名称、说明、权限点、排序）。内置的超级管理员角色不能改，其余内置角色的权限可以调整。"""
        role = self.get_object()
        serializer = RoleUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        role = update_role(role, serializer.validated_data)
        _log(request, TARGET_ROLE, role.pk, f"编辑角色 {role.code}（{role.name}），权限 {len(role.permissions)} 项")
        return ok(self._data(role))

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        """删除角色：内置角色不可删；仍有管理员使用时不可删。"""
        role = self.get_object()
        _log(request, TARGET_ROLE, role.pk, f"删除角色 {role.code}（{role.name}）")
        delete_role(role)
        return ok(None)

    @action(detail=False, methods=["get"], url_path="permissions")
    def permissions(self, request: Request) -> JsonResponse:
        """权限点目录（按模块分组），供权限树渲染。"""
        return ok({"modules": permission_catalog()})
