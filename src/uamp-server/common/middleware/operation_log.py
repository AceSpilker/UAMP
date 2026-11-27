"""操作日志：已登录管理员的非 GET 请求在响应后自动写一条操作日志，业务代码不需要手工埋点。

- 动作名取自视图类上的 log_action（字典：键是 ViewSet 的 action 名；或字符串）；
- 操作对象与说明由视图在处理过程中用 set_log_meta(request, …) 补充；
- 请求参数经脱敏后保存：名称含 password / secret / token 的字段一律丢弃，
  视图还可以用 log_mask_fields 指定额外要丢弃的字段（如授权码明文字段 code）；
- 登录成功、登录失败、登出发生在管理员身份确立之前，由登录服务自己调用 write_operation_log。
"""
from __future__ import annotations

import json
import logging
import time

from ..utils.logmeta import get_log_meta
from ..utils.masking import mask_params

logger = logging.getLogger("uamp.audit")

SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
LOGGED_PREFIXES = ("/api/v1/admin/", "/api/v1/manage/")


def _view_class(view_func):
    return getattr(view_func, "view_class", None) or getattr(view_func, "cls", None)


def _action_name(request, view_func) -> str | None:
    cls = _view_class(view_func)
    if cls is None:
        return None
    declared = getattr(cls, "log_action", None)
    if isinstance(declared, str):
        return declared
    actions = getattr(view_func, "actions", None) or {}        # DRF ViewSet 的方法 → action 映射
    action = actions.get(request.method.lower())
    if isinstance(declared, dict):
        return declared.get(action) if action else None
    return action


def _request_params(request) -> object:
    content_type = request.content_type or ""
    if "json" in content_type:
        try:
            return json.loads(request.body.decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            return {"_raw": "<无法解析的请求体>"}
    if "form" in content_type:
        data = request.POST.dict()
        files = {name: request.FILES[name] for name in request.FILES}
        return {**data, **files}
    return None


def _response_message(response) -> str | None:
    try:
        body = json.loads(response.content.decode("utf-8")) if response.content else None
    except (ValueError, UnicodeDecodeError, AttributeError):
        return None
    if isinstance(body, dict):
        detail = (body.get("data") or {}).get("detail") if isinstance(body.get("data"), dict) else None
        return str(body.get("message") or "")[:512] + (f"：{detail}" if detail else "")
    return None


class OperationLogMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        try:
            self._record(request, response)
        except Exception:                                   # 记日志失败不能影响业务响应
            logger.exception("写操作日志失败")
        return response

    def _record(self, request, response) -> None:
        if request.method in SAFE_METHODS or not request.path_info.startswith(LOGGED_PREFIXES):
            return
        from ..context import get_admin_id

        admin_id = get_admin_id()
        meta = get_log_meta(request)
        # 匿名请求不记录（登录相关日志由登录服务自己写），除非视图明确要求
        if not admin_id and not meta.get("force"):
            return
        view_func = getattr(request, "_uamp_view", None)
        cls = _view_class(view_func) if view_func else None
        action = meta.get("action") or (_action_name(request, view_func) if view_func else None)
        if not action:
            return
        started = getattr(request, "_uamp_started", None)
        duration_ms = int((time.perf_counter() - started) * 1000) if started else None
        extra_drops = tuple(meta.get("mask_fields", ())) + tuple(getattr(cls, "log_mask_fields", ()) or ())
        params = mask_params(_request_params(request), drop_fields=extra_drops)
        status = response.status_code
        from apps.audit.services import write_operation_log

        write_operation_log(
            request=request,
            admin_id=admin_id or None,
            username=(getattr(request.user, "username", "") if admin_id else meta.get("username")),
            module=meta.get("module") or getattr(cls, "log_module", None) or "",
            action=str(action),
            target_type=meta.get("target_type"),
            target_id=meta.get("target_id"),
            description=meta.get("description", ""),
            params=params,
            result="success" if status < 400 else "failed",
            status_code=status,
            error_message=None if status < 400 else _response_message(response),
            duration_ms=duration_ms,
        )

    def process_view(self, request, view_func, view_args, view_kwargs):
        request._uamp_view = view_func
        request._uamp_started = time.perf_counter()
        return
