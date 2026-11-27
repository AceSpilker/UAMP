"""链路标识：为每个请求生成或透传 trace_id，挂到 request、响应头与全部日志记录上。

这个中间件排在最前：
- 请求结束时由它清空线程上下文（trace_id、当前管理员），不留到同一线程的下一个请求或后续任务里；
- 中间件层抛出的业务异常（如后台 IP 名单）不经过 DRF 的异常处理器，由这里收敛为统一响应体。
"""
from __future__ import annotations

import logging
import re
import time

from ..context import clear_context, get_admin_id, new_trace_id, set_trace_id
from ..exceptions.errors import BizError
from ..logging import log_event
from ..responses.json import fail
from ..utils.client import get_client_ip

logger = logging.getLogger("uamp.request")

TRACE_ID_RE = re.compile(r"^[0-9a-fA-F]{8,64}$")
# 不记访问日志的路径：探针与静态资源
QUIET_PATHS = ("/healthz", "/readyz")


class TraceIdMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        incoming = request.headers.get("X-Trace-Id", "")
        trace_id = incoming.lower() if TRACE_ID_RE.fullmatch(incoming) else new_trace_id()
        set_trace_id(trace_id)
        request.trace_id = trace_id
        start = time.perf_counter()
        ip = get_client_ip(request)
        quiet = any(request.path_info.startswith(p) for p in QUIET_PATHS)
        response = None
        if not quiet:
            logger.info("请求进入: %s %s ip=%s", request.method, request.path, ip)
        try:
            try:
                response = self.get_response(request)
            except BizError as exc:                        # 中间件层抛出的业务异常
                response = fail(exc.code, exc.message, exc.data, exc.http_status)
        finally:
            status = getattr(response, "status_code", 500)
            duration_ms = int((time.perf_counter() - start) * 1000)
            if not quiet:
                log_event(
                    logger,
                    logging.INFO,
                    f"请求完成: {request.method} {request.path} {status} {duration_ms}ms",
                    method=request.method,
                    path=request.path,
                    status=status,
                    duration_ms=duration_ms,
                    admin_id=get_admin_id(),
                    ip=ip,
                )
            clear_context()
        response["X-Trace-Id"] = trace_id
        return response
