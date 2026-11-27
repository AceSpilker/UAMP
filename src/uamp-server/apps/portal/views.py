"""门户接口：授权用户凭授权码进入门户之后的全部接口（/api/v1/portal/）。

- platform：匿名，平台公开信息；
- verify：匿名，验证授权码并创建会话，令牌写进 HttpOnly Cookie uamp_session；
- session / renew / apps：要求在线会话；门户自己的接口请求都算一次活动（自动续期）；
- logout：匿名接口，有会话就结束它并清除 Cookie。

验证与退出接口的 Origin 校验由后台守卫中间件完成（这两个接口没有 CSRF 令牌，靠 Origin 校验防止第三方页面
诱导用户的浏览器提交请求），这里不重复做。
"""
from __future__ import annotations

from django.conf import settings
from django.http import JsonResponse
from rest_framework.permissions import AllowAny
from rest_framework.request import Request
from rest_framework.views import APIView

from apps.authorization.services import verify
from apps.permission.authentication import AllowAnyWithSession, HasPortalSession, PortalSessionAuthentication
from apps.permission.services.session import (
    COOKIE_NAME,
    REASON_LOGOUT,
    STATUS_ENDED,
    SessionStore,
)
from common.exceptions.errors import SESSION_INVALID, BizError
from common.responses.json import ok
from common.throttling import VerifyRateThrottle
from common.utils.client import get_client_ip, get_user_agent

from .serializers import RenewResultSerializer, VerifySerializer, platform_info, portal_session_data, redirect_target


def active_session(request: Request) -> SessionStore:
    """当前会话，并记一次活动（请求本身算活动，自动续期）。授权码已失效或会话已结束时按未登录处理。"""
    store = request.portal_session
    if not store.record_activity():
        raise BizError(SESSION_INVALID)
    return store


class PlatformView(APIView):
    """GET platform/：平台公开信息（匿名）。"""

    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request: Request) -> JsonResponse:
        return ok(platform_info())


class VerifyView(APIView):
    """POST verify/：验证授权码并创建会话（匿名）。响应下发 HttpOnly Cookie uamp_session。"""

    authentication_classes = [PortalSessionAuthentication]
    permission_classes = [AllowAnyWithSession]
    throttle_classes = [VerifyRateThrottle]

    def post(self, request: Request) -> JsonResponse:
        serializer = VerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        current = getattr(request, "portal_session", None)
        session, token = verify(
            serializer.validated_data["code"],
            get_client_ip(request),
            get_user_agent(request),
            exclude_session_id=current.id if current is not None else None,
        )
        if current is not None:
            # 同一浏览器只保留一个会话：重新验证成功后旧令牌随之失效，不存在会话固定问题
            current.close(STATUS_ENDED, REASON_LOGOUT)
        store = SessionStore.from_row(session)
        response = ok({
            "redirect": redirect_target(request.query_params.get("redirect")),
            "session": portal_session_data(store),
        })
        # 令牌只在 Cookie 里：Path=/、HttpOnly、SameSite=Lax（从外部链接点进应用页面时 Cookie 仍然随请求发送）
        response.set_cookie(
            COOKIE_NAME,
            token,
            max_age=max(store.remaining_seconds(), 1),     # Cookie 的存活期等于会话的剩余有效期
            path="/",
            httponly=True,
            samesite="Lax",
            secure=not settings.DEBUG,
        )
        return response


class SessionView(APIView):
    """GET session/：当前会话。门户守卫以这个接口的结果为准，不在前端根据时间自行判断。"""

    authentication_classes = [PortalSessionAuthentication]
    permission_classes = [HasPortalSession]

    def get(self, request: Request) -> JsonResponse:
        return ok(portal_session_data(active_session(request)))


class RenewView(APIView):
    """POST renew/：自动续期心跳，门户每 60 秒调用一次。系统参数关闭自动续期时原值返回。"""

    authentication_classes = [PortalSessionAuthentication]
    permission_classes = [HasPortalSession]

    def post(self, request: Request) -> JsonResponse:
        store = active_session(request)
        result = {"expires_at": store.expires_at, "duration_minutes": store.duration_minutes}
        return ok(RenewResultSerializer(result).data)


class LogoutView(APIView):
    """POST logout/：退出，结束会话并清除 Cookie（匿名接口：没有会话时也返回成功）。"""

    authentication_classes = [PortalSessionAuthentication]
    permission_classes = [AllowAnyWithSession]

    def post(self, request: Request) -> JsonResponse:
        store = getattr(request, "portal_session", None)
        if store is not None:
            store.close(STATUS_ENDED, REASON_LOGOUT)        # 删除 Redis 键，会话记录置为 ended
        response = ok(None)
        # 清除浏览器 Cookie（名称、路径与下发时一致，浏览器才会删掉它）
        response.delete_cookie(COOKIE_NAME, path="/", samesite="Lax")
        return response


class AppsView(APIView):
    """GET apps/：门户菜单，按分组组织。只包含这个会话已授权且启用、开启显示、有启用主规则的应用。"""

    authentication_classes = [PortalSessionAuthentication]
    permission_classes = [HasPortalSession]

    def get(self, request: Request) -> JsonResponse:
        store = active_session(request)
        from apps.application.services import build_portal_menu  # 其他模块的服务：延迟导入

        return ok({"groups": build_portal_menu(store.app_ids())})


__all__ = ["AppsView", "LogoutView", "PlatformView", "RenewView", "SessionView", "VerifyView"]
