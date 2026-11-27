"""Nginx 配置管理的服务：状态、预览、校验、发布、回滚、配置历史。

其他模块（工作台、运行监控）只需要两个函数：nginx_status() 与 recent_publishes()。
对外只抛 BizError；Agent 的错误在这里翻译成平台错误码（30006–30012）。
"""
from .agent_client import agent_errors, get_client, reset_client, translate
from .history import (
    current_version,
    get_history,
    history_detail,
    history_diff,
    history_queryset,
    history_rows,
    next_version_no,
    publisher_name,
    recent_publishes,
)
from .preview import build_preview
from .publish import publish_config, rollback_config, validate_config
from .status import agent_status, drifted, error_log, live_config, nginx_status, reload_config

__all__ = [
    "agent_errors",
    "agent_status",
    "build_preview",
    "current_version",
    "drifted",
    "error_log",
    "get_client",
    "get_history",
    "history_detail",
    "history_diff",
    "history_queryset",
    "history_rows",
    "live_config",
    "next_version_no",
    "nginx_status",
    "publish_config",
    "publisher_name",
    "recent_publishes",
    "reload_config",
    "reset_client",
    "rollback_config",
    "translate",
    "validate_config",
]
