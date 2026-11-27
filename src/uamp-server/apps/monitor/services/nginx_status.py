"""Nginx 运行状态的转发。实现与缓存都在 nginx_manager（别的组）：Agent 部分缓存 10 秒，多个页面同时刷新不会压垮 Agent。
这里只做延迟导入，供"运行监控 → Nginx 服务状态"接口与工作台使用。"""
from __future__ import annotations

from typing import Any


def nginx_status(*, force: bool = False) -> dict[str, Any]:
    """NginxStatus（契约第 8 节）。force=True 时跳过 Agent 状态的 10 秒缓存。"""
    from apps.nginx_manager.services import nginx_status as _nginx_status

    return _nginx_status(force=force)


__all__ = ["nginx_status"]
