"""内部鉴权接口：只供 Nginx 的 auth_request 子请求与 error_page 调用，外部访问一律 404。

- verify：按"会话 → 授权码 → 应用授权"核对，只返回状态码（200 / 401 / 403）与三个 X-Uamp-* 响应头，不带响应体；
- unauthenticated / forbidden：鉴权不通过时由 Nginx 另起请求调用这里，区分"页面导航"与"接口请求"——
  页面导航 302 跳转（带回跳地址），接口请求返回 JSON（401 / 403）。

来源不合法（没有 X-Original-URI，或来源地址不在 Nginx 所在网段）一律 404，不暴露接口是否存在。
任何异常都按 500 返回（不放行），由全局异常处理器记录带 trace_id 的日志。
"""
from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any
from urllib.parse import quote

from django.http import Http404, HttpRequest, HttpResponse, HttpResponseRedirect
from rest_framework.request import Request
from rest_framework.views import APIView

from common.exceptions.errors import ERRORS, SESSION_INVALID
from common.permissions import InternalOnly
from common.responses.json import fail

from .services.access import check_access, forbidden_reason
from .services.session import COOKIE_NAME

REDIRECT_MAX_LENGTH = 2048           # 回跳地址的长度上限，过长的原始地址截断后再编码


class AuthVerifyView(APIView):
    """Nginx auth_request 子请求。子请求固定为 GET，携带原始请求的 Cookie 与自定义头。"""

    authentication_classes = []            # 不走 DRF 认证，直接读 Cookie
    permission_classes = [InternalOnly]    # 只接受来自 Nginx 的内部调用
    throttle_classes = []                  # 鉴权接口不启用限流：应用的高频静态资源请求会被误伤

    def get(self, request: Request) -> HttpResponse:
        # 结果只有状态码与三个响应头，不带响应体；响应头由 Nginx 写入访问日志，用于关联会话与授权码
        result = check_access(request.COOKIES.get(COOKIE_NAME, ""), request.headers.get("X-Original-URI", ""))
        if result.allowed and result.session is not None and result.app is not None:
            session = result.session
            return HttpResponse(
                status=200,
                headers={
                    "X-Uamp-Session": session.public_id,     # 会话 id
                    "X-Uamp-Code": session.code_public_id,   # 授权码 id
                    "X-Uamp-App": result.app.code,           # 应用编码
                },
            )
        return HttpResponse(status=result.status)


def is_page_navigation(request: HttpRequest) -> bool:
    """浏览器地址栏打开页面（应跳转到验证页）还是接口 / 静态资源请求（应返回 JSON 状态码）。"""
    dest = request.headers.get("Sec-Fetch-Dest")
    if dest:                                       # 现代浏览器都会带
        return dest == "document"
    accept = request.headers.get("Accept", "")
    return "text/html" in accept and "application/json" not in accept   # 旧浏览器兜底


def _original_uri(request: HttpRequest) -> str:
    return request.headers.get("X-Original-URI", "/")


def _encoded_uri(request: HttpRequest) -> str:
    """原始地址做完整编码：带查询串的深链接（如 /data/list?page=2&kw=a）验证后也能准确回跳。"""
    return quote(_original_uri(request)[:REDIRECT_MAX_LENGTH], safe="")


def _internal_only(view: Callable[..., HttpResponse]) -> Callable[..., HttpResponse]:
    """与 InternalOnly 相同的来源校验，用于下面的普通 Django 视图：不合法一律 404。"""

    @wraps(view)
    def wrapper(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        try:
            InternalOnly().has_permission(request, None)
        except Http404:
            return HttpResponse(status=404)
        return view(request, *args, **kwargs)

    return wrapper


@_internal_only
def unauthenticated(request: HttpRequest) -> HttpResponse:
    """鉴权返回 401 之后：页面导航 302 到验证页并带回跳地址；否则 401 JSON（20011）。顺便清掉已失效的 Cookie。"""
    if request.method == "GET" and is_page_navigation(request):
        resp: HttpResponse = HttpResponseRedirect(f"/?redirect={_encoded_uri(request)}")
    else:
        resp = fail(SESSION_INVALID, ERRORS[SESSION_INVALID][0], {"redirect": "/"}, status=401)
    resp.delete_cookie(COOKIE_NAME)                # 清掉已失效的 Cookie
    return resp


@_internal_only
def forbidden(request: HttpRequest) -> HttpResponse:
    """鉴权返回 403 之后：页面导航 302 到门户并提示无权限；否则 403 JSON（20012 不在授权范围 / 20013 应用已停用）。"""
    if request.method == "GET" and is_page_navigation(request):
        return HttpResponseRedirect(f"/portal?forbidden={_encoded_uri(request)}")
    code = forbidden_reason(request.COOKIES.get(COOKIE_NAME, ""), _original_uri(request))
    return fail(code, ERRORS[code][0], status=403)


__all__ = ["AuthVerifyView", "forbidden", "is_page_navigation", "unauthenticated"]
