"""Nginx 状态：Agent 的运行状态（缓存 10 秒）+ 数据库里的当前生效版本 + 规则同步情况。

Agent 是旁路组件：它不可达时只影响发布、回滚与状态查询，不影响用户访问。状态页在 Agent 不可达时
一律显示"未知"，不沿用上一次的值——把过期的运行状态当成现状展示，比没有更糟。
"""
from __future__ import annotations

import copy
import datetime
import logging
import re
import zoneinfo

from apps.proxy.services import pending_rule_count, rules_hash
from common import cache
from common.cache import Keys
from common.exceptions.errors import BizError, param_error
from common.utils.time import format_dt, parse_iso8601

from .agent_client import agent_errors, get_client
from .history import current_version, publisher_name

logger = logging.getLogger("uamp.nginx")

AGENT_STATUS_TTL = 10
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
PATH_KEYS = ("nginx_bin", "nginx_etc", "fragment_path", "pid_file", "error_log")
MAX_LOG_LINES = 1000
DEFAULT_LOG_LINES = 200
_PLAIN_TIME = re.compile(r"\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(?:\.\d+)?")
_ISO_TIME = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?")

UNREACHABLE: dict = {
    "reachable": False,
    "running": False,
    "master_pid": None,
    "workers": None,
    "version": None,
    "started_at": None,
    "last_reload_at": None,
    "fragment": {"exists": False, "size": None, "hash": None, "modified_at": None},
    "paths": dict.fromkeys(PATH_KEYS),
    "upstream_allowlist": [],
    "upstream_domain_allowlist": [],
    "agent_version": None,
    "error": "Agent 不可达",
}


def _time(value) -> str | None:
    """Agent 给的时间统一成 YYYY-MM-DD HH:mm:ss。

    Agent 按自己所在的时区（Asia/Shanghai）给出本地时间，兼容三种写法：
    "2026-11-25 21:30:00"、ISO 8601（带或不带偏移）、Unix 时间戳（按北京时间换算）。
    """
    if value in (None, ""):
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        moment = datetime.datetime.fromtimestamp(value, tz=zoneinfo.ZoneInfo("Asia/Shanghai"))
        return moment.strftime(DATETIME_FORMAT)
    text = str(value).strip()
    if _PLAIN_TIME.fullmatch(text):
        return text[:19]
    if _ISO_TIME.fullmatch(text):
        return format_dt(parse_iso8601(text))
    return text[:64]


def _int(value) -> int | None:
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _mapping(value) -> dict:
    return value if isinstance(value, dict) else {}


def _normalize(data: dict) -> dict:
    fragment, paths = _mapping(data.get("fragment")), _mapping(data.get("paths"))
    return {
        "reachable": True,
        "running": bool(data.get("running")),
        "master_pid": _int(data.get("master_pid")),
        "workers": _int(data.get("workers")),
        "version": data.get("version"),
        "started_at": _time(data.get("started_at")),
        "last_reload_at": _time(data.get("last_reload_at")),
        "fragment": {
            "exists": bool(fragment.get("exists")),
            "size": _int(fragment.get("size")),
            "hash": fragment.get("hash"),
            "modified_at": _time(fragment.get("modified_at")),
        },
        "paths": {key: paths.get(key) for key in PATH_KEYS},
        "upstream_allowlist": [str(item) for item in data.get("upstream_allowlist") or []],
        "upstream_domain_allowlist": [str(item) for item in data.get("upstream_domain_allowlist") or []],
        "agent_version": data.get("agent_version"),
        "error": None,
    }


def agent_status(force: bool = False) -> dict:
    """Agent 的运行状态，缓存 10 秒（多个页面同时刷新不会压垮 Agent）。不可达时返回全空的结构并带上原因。

    不可达的结果同样缓存 10 秒：Agent 没起来时，每次刷新都要等连接超时。
    """
    if not force:
        cached = cache.get(Keys.AGENT_STATUS)
        if isinstance(cached, dict) and "reachable" in cached:
            return cached
    try:
        with agent_errors(action="status"):
            result = _normalize(get_client().status())
    except BizError as exc:                    # 连不上、令牌不一致、响应不是约定的结构
        result = {**copy.deepcopy(UNREACHABLE), "error": str((exc.data or {}).get("detail") or exc.message)}
    cache.set(Keys.AGENT_STATUS, result, AGENT_STATUS_TTL)
    return result


def pending_changes(current) -> int:
    """待发布变更数：config_status = pending 的规则条数。

    删除规则（或删除应用）之后没有剩下任何待发布的规则，但线上的 location 还在：
    这时按"当前规则指纹 ≠ 当前生效版本的指纹"判断，仍然报 1 条，提醒需要重新发布。
    """
    count = pending_rule_count()
    if count == 0 and current is not None and rules_hash() != current.rules_hash:
        return 1
    return count


def drifted(current, *, reachable: bool, live_hash: str | None, live_content: str | None = None,
            exists: bool = True) -> bool:
    """线上片段与当前生效版本是否不一致：有人手工改过文件，或片段文件不见了。

    Agent 不可达、或平台还没有生效版本时无从比较，不算漂移。Agent 没有给出哈希时退回直接比内容。
    """
    if not reachable or current is None:
        return False
    if not exists:
        return True
    if live_hash:
        return live_hash != current.content_hash
    return (live_content or "") != current.content


def nginx_status(force: bool = False) -> dict:
    """NginxStatus（契约第 8 节）。工作台与监控页也用它。"""
    agent = agent_status(force)
    current = current_version()
    reachable = bool(agent.get("reachable"))
    fragment = _mapping(agent.get("fragment"))
    live_hash = fragment.get("hash") if reachable else None
    current_hash = current.content_hash if current is not None else None
    drift = drifted(current, reachable=reachable, live_hash=live_hash, exists=bool(fragment.get("exists")))

    def present(key: str):
        """Agent 不可达时运行项一律为空，不沿用上一次的值。"""
        return agent.get(key) if reachable else None

    return {
        "reachable": reachable,
        "running": bool(agent.get("running")) if reachable else False,
        "version": present("version"),
        "master_pid": present("master_pid"),
        "workers": present("workers"),
        "started_at": present("started_at"),
        "last_reload_at": present("last_reload_at"),
        "current_version": current.version_no if current is not None else None,
        "current_version_id": current.pk if current is not None else None,
        "published_at": format_dt(current.published_at) if current is not None else None,
        "published_by": publisher_name(current),
        "pending_changes": pending_changes(current),
        "drifted": drift,
        "live_hash": live_hash,
        "current_hash": current_hash,
        "fragment_size": fragment.get("size") if reachable else None,
        "fragment_modified_at": fragment.get("modified_at") if reachable else None,
        "agent": {
            **{key: agent["paths"].get(key) for key in PATH_KEYS},
            "upstream_allowlist": list(agent.get("upstream_allowlist") or []),
            "upstream_domain_allowlist": list(agent.get("upstream_domain_allowlist") or []),
        },
        "agent_error": agent.get("error"),
    }


def reload_config() -> dict:
    """重载当前配置（不改变文件）：{reloaded: true, steps}。"""
    with agent_errors(action="reload"):
        data = get_client().reload()
    return {"reloaded": bool(data.get("reloaded", True)), "steps": data.get("steps") or []}


def error_log(lines: int = DEFAULT_LOG_LINES) -> dict:
    """错误日志尾部：{lines: string[], truncated}。行数 1–1000。"""
    try:
        count = int(lines)
    except (TypeError, ValueError):
        raise param_error("lines", "行数必须是整数") from None
    if not 1 <= count <= MAX_LOG_LINES:
        raise param_error("lines", f"行数在 1 到 {MAX_LOG_LINES} 之间")
    with agent_errors(action="error-log"):
        data = get_client().error_log(count)
    rows = data.get("lines")
    return {
        "lines": [str(line) for line in rows] if isinstance(rows, list) else [],
        "truncated": bool(data.get("truncated")),
    }


def live_config() -> dict:
    """线上生效的片段（直接问 Agent，不走状态缓存）：{reachable, content, hash, size, modified_at}。"""
    try:
        with agent_errors(action="config"):
            data = get_client().current_config()
    except BizError as exc:
        return {"reachable": False, "content": None, "hash": None, "size": None, "modified_at": None,
                "error": str((exc.data or {}).get("detail") or exc.message)}
    return {
        "reachable": True, "content": data.get("content"), "hash": data.get("hash"),
        "size": _int(data.get("size")), "modified_at": _time(data.get("modified_at")), "error": None,
    }


__all__ = [
    "agent_status",
    "drifted",
    "error_log",
    "live_config",
    "nginx_status",
    "pending_changes",
    "reload_config",
]
