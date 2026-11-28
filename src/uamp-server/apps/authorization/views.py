"""授权码、使用记录的管理接口。

视图只做三件事：声明认证 / 权限点 / 日志动作 → 调用服务 → 返回 ok(data)。参数校验在序列化器，规则判断在服务层。
授权码明文只在生成与重新签发的响应里出现；操作日志里只记录授权码 id 与掩码（入参里的 code 字段被丢弃）。
"""
from __future__ import annotations

from typing import Any

from django.http import HttpResponse, JsonResponse
from django.utils import timezone
from rest_framework import mixins, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request

from apps.permission.services.access import code_sessions, sessions_by_ids
from common.exceptions.errors import FORBIDDEN, NOT_FOUND, BizError
from common.pagination import StandardPagination
from common.permissions import RolePermission, match_permission
from common.responses.json import ok
from common.utils.export import xlsx_response
from common.utils.logmeta import set_log_meta
from common.utils.time import format_dt

from .filters import AuthCodeFilter, AuthUsageFilter
from .models import AuthCode, AuthCodeUsage
from .serializers import (
    AuthCodeAssignSerializer,
    AuthCodeBatchReissueSerializer,
    AuthCodeExtendSerializer,
    AuthCodeInputSerializer,
    AuthCodeReissueSerializer,
    AuthCodeRevokeSessionsSerializer,
    AuthCodeSerializer,
    AuthCodeUpdateSerializer,
    AuthUsageSerializer,
    SessionInfoSerializer,
    SessionListQuerySerializer,
)
from .services import (
    assign_apps,
    assigned_apps,
    code_stats,
    create_codes,
    delete_code,
    disable_code,
    enable_code,
    extend_code,
    reissue_code,
    reissue_codes,
    revoke_sessions,
    update_code,
)
from .services.code import format_hint
from .services.usage import RESULT_SUCCESS

EXPORT_LIMIT = 100_000               # 导出 CSV 的行数上限
TARGET_TYPE = "auth_code"            # 操作日志里的对象类型


def _log_target(request: Request, code: AuthCode, description: str, **extra: Any) -> None:
    """操作日志的对象与说明：只记授权码 id 与掩码，不出现明文。"""
    set_log_meta(request, target_type=TARGET_TYPE, target_id=str(code.pk), description=description, **extra)


def _ids_text(codes: list[AuthCode]) -> str:
    """批量操作的对象 id：同一批连续的 id 记成"首-末"，避免超过字段长度。"""
    if len(codes) <= 1:
        return str(codes[0].pk)
    return f"{codes[0].pk}-{codes[-1].pk}"


def _plaintexts(result: list[tuple[AuthCode, str]]) -> list[dict]:
    return [{"id": code.pk, "code": plain} for code, plain in result]


class AuthCodeViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.GenericViewSet,
):
    """授权码管理：/manage/auth-codes/。更新是整体替换语义，不提供 PATCH。"""

    queryset = AuthCode.objects.all()
    serializer_class = AuthCodeSerializer
    filterset_class = AuthCodeFilter
    pagination_class = StandardPagination
    lookup_value_regex = r"\d+"       # reissue/ 这类列表路由不会被当成 id
    http_method_names = ["get", "post", "put", "delete", "head", "options"]
    permission_classes = [IsAuthenticated, RolePermission]
    required_permissions = {
        "list": "auth:code:list",
        "retrieve": "auth:code:view",
        "create": "auth:code:create",
        "update": "auth:code:update",
        "destroy": "auth:code:delete",
        "enable": "auth:code:enable",
        "disable": "auth:code:enable",
        "extend": "auth:code:extend",
        "reissue": "auth:code:reissue",
        "reissue_batch": "auth:code:reissue",
        "revoke_sessions": "auth:code:revoke-session",
        "applications": "auth:code:view",
        "sessions": "auth:code:view",
    }
    log_module = "auth"
    log_action = {
        "create": "auth.code.create",
        "update": "auth.code.update",
        "destroy": "auth.code.delete",
        "enable": "auth.code.enable",
        "disable": "auth.code.disable",
        "extend": "auth.code.extend",
        "reissue": "auth.code.reissue",
        "reissue_batch": "auth.code.reissue",
        "revoke_sessions": "auth.code.revoke_session",
        "applications": "auth.code.assign",
    }
    log_mask_fields = ("code",)       # 入参里的授权码明文不进操作日志

    # ---- 序列化：在线会话数与已授权应用按当前页一次算好，避免逐行查库
    def _context(self, codes: list[AuthCode]) -> dict:
        stats = code_stats([code.pk for code in codes])
        return {**self.get_serializer_context(), "stats": stats}

    def _serialize(self, code: AuthCode) -> dict:
        return AuthCodeSerializer(code, context=self._context([code])).data

    def _page(self, queryset: Any) -> list:
        return list(self.paginate_queryset(queryset) or [])

    def list(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        rows = self._page(self.filter_queryset(self.get_queryset()))
        data = AuthCodeSerializer(rows, many=True, context=self._context(rows)).data
        return self.get_paginated_response(data)

    def retrieve(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        return ok(self._serialize(self.get_object()))

    # ---- 生成、编辑、删除
    def create(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        serializer = AuthCodeInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        created = create_codes(serializer.validated_data)
        codes = [code for code, _plain in created]
        if codes[0].kind == "custom":
            description = f"新增自定义授权码 #{codes[0].pk}（{codes[0].code_hint}）"
        else:
            description = f"生成授权码 {len(codes)} 个：{codes[0].name}"
        set_log_meta(request, target_type=TARGET_TYPE, target_id=_ids_text(codes), description=description)
        # 明文只在这次响应里返回一次，之后任何接口都只能得到掩码
        return ok({"codes": _plaintexts(created), "count": len(created)})

    def update(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        code = self.get_object()
        context = {**self.get_serializer_context(), "code": code}
        serializer = AuthCodeUpdateSerializer(data=request.data, context=context)
        serializer.is_valid(raise_exception=True)
        code = update_code(code, serializer.validated_data)
        _log_target(request, code, f"编辑授权码 #{code.pk}（{format_hint(code.code_hint, code.kind)}）")
        return ok(self._serialize(code))

    def destroy(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        code = self.get_object()
        _log_target(request, code, f"删除授权码 #{code.pk}（{format_hint(code.code_hint, code.kind)}）")
        delete_code(code)
        return ok(None)

    # ---- 启用、禁用、延期
    @action(detail=True, methods=["post"])
    def enable(self, request: Request, pk: str | None = None) -> JsonResponse:
        code = self.get_object()
        enable_code(code)
        _log_target(request, code, f"启用授权码 #{code.pk}")
        return ok(self._serialize(code))

    @action(detail=True, methods=["post"])
    def disable(self, request: Request, pk: str | None = None) -> JsonResponse:
        code = self.get_object()
        disable_code(code)
        _log_target(request, code, f"禁用授权码 #{code.pk}，在线会话已全部下线")
        return ok(self._serialize(code))

    @action(detail=True, methods=["post"])
    def extend(self, request: Request, pk: str | None = None) -> JsonResponse:
        code = self.get_object()
        serializer = AuthCodeExtendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        expire_at = serializer.validated_data["expire_at"]
        expire_now = expire_at is not None and expire_at <= timezone.now()
        code = extend_code(code, expire_at)
        if expire_now:
            _log_target(request, code, f"授权码 #{code.pk} 提前失效，在线会话已全部下线", action="auth.code.expire_now")
        else:
            ended = "永久有效" if code.expire_at is None else format_dt(code.expire_at)
            _log_target(request, code, f"授权码 #{code.pk} 结束时间调整为 {ended}")
        return ok(self._serialize(code))

    # ---- 重新签发
    @action(detail=True, methods=["post"])
    def reissue(self, request: Request, pk: str | None = None) -> JsonResponse:
        code = self.get_object()
        serializer = AuthCodeReissueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        kind = serializer.validated_data["kind"]
        code, plain = reissue_code(code, kind, serializer.validated_data.get("code"))
        _log_target(request, code, f"重新签发授权码 #{code.pk}，在线会话已全部下线")
        return ok({"id": code.pk, "code": plain, "kind": kind, "code_hint": format_hint(code.code_hint, code.kind)})

    @action(detail=False, methods=["post"], url_path="reissue")
    def reissue_batch(self, request: Request) -> JsonResponse:
        """批量重新签发（结果弹窗里的"重新生成"）：只限系统生成的授权码。"""
        serializer = AuthCodeBatchReissueSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        kind = serializer.validated_data.get("kind") or "generated"
        result = reissue_codes(serializer.validated_data["ids"], kind)
        codes = [code for code, _plain in result]
        set_log_meta(
            request,
            target_type=TARGET_TYPE,
            target_id=_ids_text(codes),
            description=f"批量重新签发 {len(codes)} 个授权码",
        )
        return ok({"codes": _plaintexts(result), "count": len(result)})

    # ---- 强制下线
    @action(detail=True, methods=["post"], url_path="revoke-sessions")
    def revoke_sessions(self, request: Request, pk: str | None = None) -> JsonResponse:
        code = self.get_object()
        serializer = AuthCodeRevokeSessionsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        session_id = serializer.validated_data.get("session_id")
        revoked = revoke_sessions(code, session_id)
        scope = f"会话 {session_id}" if session_id else "全部在线会话"
        _log_target(request, code, f"授权码 #{code.pk} 强制下线：{scope}，共 {revoked} 个")
        return ok({"revoked": revoked})

    # ---- 授权分配
    @action(detail=True, methods=["get", "put"], url_path="applications")
    def applications(self, request: Request, pk: str | None = None) -> JsonResponse:
        """读取 / 整体替换授权的应用：{app_ids}。返回受影响的在线会话数与增加、移除的应用编码。

        两个方法合并在一个 action 上：同一个 url_path 注册两条路由时 DRF 只会命中先注册的那条，
        未映射的方法以 action=None 进入权限检查而被 403。因此这里只声明 GET 所需的 auth:code:view，
        PUT 的 auth:code:assign（职责分离的高危动作）在本方法内显式校验，超级管理员放行。
        """
        if request.method == "PUT":
            user = request.user
            granted = getattr(user, "permission_codes", ()) or ()
            if not getattr(user, "is_superuser", False) and not any(
                match_permission(str(item), "auth:code:assign") for item in granted
            ):
                raise BizError(FORBIDDEN)
            code = self.get_object()
            serializer = AuthCodeAssignSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            result = assign_apps(code, serializer.validated_data["app_ids"])
            parts = []
            if result["added"]:
                parts.append("增加 " + "、".join(result["added"]))
            if result["removed"]:
                parts.append("移除 " + "、".join(result["removed"]))
            _log_target(request, code, f"授权码 #{code.pk} 调整授权应用：{'；'.join(parts) or '无变化'}")
            return ok(result)
        return ok(assigned_apps(self.get_object()))

    # ---- 会话列表
    @action(detail=True, methods=["get"], url_path="sessions")
    def sessions(self, request: Request, pk: str | None = None) -> JsonResponse:
        """该授权码的会话列表：status 默认 active，all 表示全部。

        不走 self.get_object()：它会执行 filter_queryset，把请求上的 ?status=… 喂给列表的
        AuthCodeFilter，导致契约允许的 status=all / ended 反而报 10001。
        """
        code = AuthCode.objects.filter(pk=pk).first()
        if code is None:
            raise BizError(NOT_FOUND)
        query = SessionListQuerySerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        status = query.validated_data.get("status") or "active"
        rows = self._page(code_sessions(code.pk, None if status == "all" else status))
        return self.get_paginated_response(SessionInfoSerializer(rows, many=True).data)


class AuthUsageViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """授权使用记录：/manage/auth-usage/（只读：列表与导出）。"""

    queryset = AuthCodeUsage.objects.select_related("code").all()
    serializer_class = AuthUsageSerializer
    filterset_class = AuthUsageFilter
    pagination_class = StandardPagination
    lookup_value_regex = r"\d+"       # export/ 不会被当成 id
    http_method_names = ["get", "head", "options"]
    permission_classes = [IsAuthenticated, RolePermission]
    required_permissions = {"list": "auth:usage:list", "export": "auth:usage:export"}

    def list(self, request: Request, *args: Any, **kwargs: Any) -> JsonResponse:
        rows = list(self.paginate_queryset(self.filter_queryset(self.get_queryset())) or [])
        sessions = sessions_by_ids({row.session_id for row in rows if row.session_id})
        context = {**self.get_serializer_context(), "sessions": sessions}
        return self.get_paginated_response(AuthUsageSerializer(rows, many=True, context=context).data)

    @action(detail=False, methods=["get"], url_path="export")
    def export(self, request: Request) -> HttpResponse:
        """按当前筛选条件导出 CSV（最多 10 万行）。只导出掩码，不出现授权码明文。"""
        rows = list(self.filter_queryset(self.get_queryset())[:EXPORT_LIMIT])
        sessions = sessions_by_ids({row.session_id for row in rows if row.session_id})
        data = []
        for row in rows:
            session = sessions.get(row.session_id)
            code = row.code if row.code_id and row.code else None
            data.append((
                format_dt(row.created_at),
                row.code_id or "",
                code.name if code else "",
                format_hint(row.code_hint, code.kind if code else "generated"),
                "成功" if row.result == RESULT_SUCCESS else "失败",
                row.reason or "",
                row.ip,
                row.device,
                row.user_agent,
                row.session_id or "",
                format_dt(session.created_at) if session else "",
                format_dt(session.ended_at) if session else "",
            ))
        columns = [
            ("时间", 20), ("授权码ID", 12), ("授权码名称", 24), ("掩码", 20), ("结果", 10),
            ("失败原因", 28), ("来源IP", 16), ("设备", 14), ("浏览器", 40), ("会话ID", 12),
            ("会话开始时间", 20), ("会话结束时间", 20),
        ]
        return xlsx_response(
            data, columns, f"auth-usage-{timezone.now():%Y%m%d%H%M%S}.xlsx", sheet_name="授权使用记录",
        )
