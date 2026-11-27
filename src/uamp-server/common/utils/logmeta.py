"""操作日志的辅助：视图把这次操作的补充信息挂到请求上，由操作日志中间件在响应后统一落库。

    set_log_meta(request, target_type="app", target_id=12, description="新增应用 DATA_SYS")
"""
from __future__ import annotations


def set_log_meta(request, **meta) -> None:
    """记录操作对象与说明：target_type、target_id、description、mask_fields（额外要丢弃的入参字段名）。"""
    existing = getattr(request, "_uamp_log_meta", None)
    if existing is None:
        existing = {}
        request._uamp_log_meta = existing
    for key, value in meta.items():
        if value is not None:
            existing[key] = value


def get_log_meta(request) -> dict:
    return getattr(request, "_uamp_log_meta", {}) or {}
