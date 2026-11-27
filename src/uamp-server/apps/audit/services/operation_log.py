"""操作日志：写入与查询。

写入有两个来源：公共层的 OperationLogMiddleware（已登录管理员的非 GET 请求在响应后自动记录），以及
发生在身份确立之前的登录成功 / 登录失败 / 登出（由登录服务调用）。任何一方调用时，记日志出错都不能
影响业务：这里只告警，不向调用方抛异常。
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from typing import Any

from django.db.models import QuerySet
from django.utils import timezone

from common.context import get_trace_id
from common.exceptions.errors import NOT_FOUND, BizError
from common.utils.client import get_client_ip
from common.utils.masking import PARAMS_MAX, mask_params

from ..filters import OperationLogFilterSet
from ..models import OperationLog

logger = logging.getLogger("uamp.audit")

DEFAULT_RANGE_DAYS = 30          # 没有给时间范围时默认看最近 30 天
RESULT_FAILED = "failed"


def write_operation_log(
    *,
    request: Any = None,
    admin_id: int | None = None,
    username: str = "",
    module: str = "",
    action: str = "",
    target_type: str | None = None,
    target_id: int | str | None = None,
    description: str = "",
    params: Any = None,
    result: str = "success",
    status_code: int = 0,
    error_message: str | None = None,
    duration_ms: int | None = None,
) -> OperationLog | None:
    """写一条操作日志，返回这条记录；写不进去时返回 None（只记一条告警，不抛异常）。

    request 传入时自动取来源 IP、请求方法、路径与链路标识。params 是请求参数：字典会先脱敏
    （名称含 password / secret / token 的字段被丢弃），字符串视为调用方已经脱敏过，只截断到 4KB。
    """
    ip = method = path = ""
    if request is not None:
        try:
            ip = get_client_ip(request) or ""
            method = str(getattr(request, "method", "") or "")
            path = str(getattr(request, "path_info", "") or "")
        except Exception:                              # 取客户端信息失败不影响记日志
            logger.warning("操作日志：读取请求信息失败", exc_info=True)
    trace_id = str(getattr(request, "trace_id", "") or "") if request is not None else ""
    try:
        return OperationLog.objects.create(
            admin_id=admin_id,
            username=_clip(username, 64),
            module=_clip(module, 32),
            action=_clip(action, 64),
            target_type=_optional(target_type, 64),
            target_id=_optional(target_id, 64),
            description=_clip(description, 512),
            method=_clip(method, 10),
            path=_clip(path, 512),
            params=_params_text(params),
            result=RESULT_FAILED if str(result).lower() in (RESULT_FAILED, "error", "failure") else "success",
            status_code=int(status_code or 0),
            error_message=_optional(error_message, 512),
            ip=_clip(ip, 64),
            duration_ms=int(duration_ms) if duration_ms is not None else None,
            trace_id=_clip(trace_id or get_trace_id(), 32),
        )
    except Exception:
        logger.warning("操作日志写入失败：module=%s action=%s target=%s", module, action, target_id, exc_info=True)
        return None


def _clip(value: Any, limit: int) -> str:
    return str(value or "")[:limit]


def _optional(value: Any, limit: int) -> str | None:
    text = str(value or "").strip()
    return text[:limit] or None


def _params_text(params: Any) -> str | None:
    if params is None:
        return None
    text = params if isinstance(params, str) else mask_params(params)
    return text[:PARAMS_MAX] if text else None


# ------------------------------------------------------------------ 查询
def filter_operation_logs(query: dict[str, Any], *, now: datetime | None = None) -> QuerySet[OperationLog]:
    """操作日志查询。query 是 OperationLogQuerySerializer 校验后的数据。

    没有给时间范围时默认看最近 30 天；只给了一端时按那一端截断。结果按创建时间倒序。
    """
    now = now or timezone.now()
    start, end = query.get("start_time"), query.get("end_time")
    if start is None and end is None:
        start = now - timedelta(days=DEFAULT_RANGE_DAYS)
    queryset = OperationLog.objects.all()
    if start is not None:
        queryset = queryset.filter(created_at__gte=start)
    if end is not None:
        queryset = queryset.filter(created_at__lte=end)
    queryset = OperationLogFilterSet(data=query, queryset=queryset).qs
    return queryset.order_by(query.get("ordering") or "-created_at", "-id")


def get_operation_log(log_id: int) -> OperationLog:
    """取一条操作日志；不存在（或已过保留期被打上删除标记）时抛 10002。"""
    log = OperationLog.objects.filter(pk=log_id).first()
    if log is None:
        raise BizError(NOT_FOUND) from None
    return log


__all__ = ["DEFAULT_RANGE_DAYS", "filter_operation_logs", "get_operation_log", "write_operation_log"]
