"""门户的授权会话认证类与权限类（common.permissions.portal 转发到这里）。

- PortalSessionAuthentication：读取 Cookie uamp_session，加载会话并挂到 request.portal_session（没有或已失效为 None）；
- HasPortalSession：没有会话时抛 BizError(20011)，HTTP 401；
- AllowAnyWithSession：匿名接口用——有会话就带上 request.portal_session，没有也放行。

DRF 要求 request.user 是一个对象才能走到权限类，所以认证成功与否都返回一个轻量的匿名用户，
是否已登录只看 request.portal_session。
"""
from __future__ import annotations

from typing import Any

from django.contrib.auth.models import AnonymousUser
from rest_framework.authentication import BaseAuthentication
from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from common.exceptions.errors import SESSION_INVALID, BizError

from .services.session import COOKIE_NAME, SessionStore


class PortalSessionAuthentication(BaseAuthentication):
    """门户会话认证：只负责加载会话，不在这里拒绝请求（拒绝与否由权限类决定）。"""

    def authenticate(self, request: Request) -> tuple[AnonymousUser, None] | None:
        token = request.COOKIES.get(COOKIE_NAME, "")
        request.portal_session = SessionStore.load(token) if token else None
        return (AnonymousUser(), None)

    def authenticate_header(self, request: Request) -> None:
        return None


class HasPortalSession(BasePermission):
    """要求已登录（有在线会话）：没有会话时返回 401 / 20011，与被代理的应用接口返回的一致。"""

    message = "会话未登录或已失效"

    def has_permission(self, request: Request, view: Any) -> bool:
        if getattr(request, "portal_session", None) is None:
            raise BizError(SESSION_INVALID)
        return True


class AllowAnyWithSession(BasePermission):
    """匿名接口（平台信息、验证、退出）：有会话则带上 request.portal_session，没有也放行。"""

    def has_permission(self, request: Request, view: Any) -> bool:
        return True


__all__ = ["AllowAnyWithSession", "HasPortalSession", "PortalSessionAuthentication"]
