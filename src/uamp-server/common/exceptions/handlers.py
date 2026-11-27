"""DRF 全局异常处理器：所有异常在这里收敛为统一响应体，视图里不再写 try/except。"""
import logging

from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.core.exceptions import ValidationError as DjangoValidationError
from django.http import Http404, JsonResponse
from rest_framework import exceptions as drf

from ..context import get_trace_id
from ..responses.json import fail
from .errors import (
    ADMIN_UNAUTHENTICATED,
    CSRF_FAILED,
    FORBIDDEN,
    NOT_FOUND,
    PARAM_INVALID,
    SERVER_ERROR,
    TOO_MANY_REQUESTS,
    BizError,
)

logger = logging.getLogger("uamp.request")

NON_FIELD_KEY = "__all__"


def _flatten(detail, prefix: str = "") -> list[tuple[str, str]]:
    """把校验错误明细（字符串、列表、字典、嵌套结构）整理成 [(字段, 提示)]，嵌套字段用点号连接。"""
    items: list[tuple[str, str]] = []
    if isinstance(detail, dict):
        for key, value in detail.items():
            if key in (NON_FIELD_KEY, "non_field_errors", "detail"):
                field = prefix
            else:
                field = f"{prefix}.{key}" if prefix else str(key)
            items.extend(_flatten(value, field))
    elif isinstance(detail, (list, tuple)):
        for value in detail:
            items.extend(_flatten(value, prefix))
    else:
        text = str(detail).strip()
        if text:
            items.append((prefix, text))
    return items


def _errors_payload(detail) -> dict:
    return {"errors": [{"field": field, "message": message} for field, message in _flatten(detail)]}


def _convert(exc) -> JsonResponse | None:
    """把已知的异常翻译成统一响应体；不认识的返回 None（按服务器内部错误处理）。"""
    if isinstance(exc, BizError):
        return fail(exc.code, exc.message, exc.data, exc.http_status)
    if isinstance(exc, drf.ValidationError):
        return fail(PARAM_INVALID, "参数错误", _errors_payload(exc.detail), 400)
    if isinstance(exc, DjangoValidationError):
        detail = exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        return fail(PARAM_INVALID, "参数错误", _errors_payload(detail), 400)
    if isinstance(exc, Http404):
        return fail(NOT_FOUND, "资源不存在", status=404)
    if isinstance(exc, (drf.NotAuthenticated, drf.AuthenticationFailed)):
        return fail(ADMIN_UNAUTHENTICATED, "管理员未登录或会话过期", status=401)
    if isinstance(exc, (drf.PermissionDenied, DjangoPermissionDenied)):
        return fail(FORBIDDEN, "无操作权限", status=403)
    if isinstance(exc, drf.Throttled):
        return fail(TOO_MANY_REQUESTS, "请求过于频繁", status=429)
    if isinstance(exc, (drf.MethodNotAllowed, drf.NotAcceptable, drf.UnsupportedMediaType, drf.ParseError)):
        return fail(PARAM_INVALID, "请求方式或内容类型不正确", status=getattr(exc, "status_code", 400))
    if isinstance(exc, drf.APIException):
        status = int(getattr(exc, "status_code", 500))
        code = SERVER_ERROR if status >= 500 else PARAM_INVALID
        return fail(code, str(exc.detail) if exc.detail else "请求失败", status=status)
    return None


def exception_handler(exc, context):
    request = context.get("request")
    trace_id = getattr(request, "trace_id", None) or get_trace_id()
    response = _convert(exc)
    if response is None:
        # 未预料到的异常：不把堆栈返回给调用方，只给 trace_id，完整堆栈在服务端日志里
        logger.exception(
            "未处理的异常: %s %s",
            getattr(request, "method", "?"),
            getattr(request, "path", "?"),
        )
        response = fail(SERVER_ERROR, "服务器内部错误", {"trace_id": trace_id}, 500)
    if response.status_code >= 500:
        logger.error(
            "请求返回 %s: %s %s [%s] %s",
            response.status_code,
            getattr(request, "method", "?"),
            getattr(request, "path", "?"),
            getattr(exc, "code", "-"),
            exc,
        )
    return response


def csrf_failure(request, reason: str = ""):
    """Django 的 CSRF 中间件拒绝请求时（非 DRF 视图）的响应。"""
    return fail(CSRF_FAILED, "CSRF 校验失败", status=403)
