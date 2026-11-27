"""系统参数读写与缓存。

读取统一走 get_config(key) / get_configs()：先读 Redis（整包缓存，10 分钟），未命中再查库。
参数保存后删除缓存键，下一次读取即为新值——正确性靠"谁改数据谁删键"保证，过期时间只是兜底。
"""

from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import urlsplit

from django.db import IntegrityError, transaction

from common import cache
from common.cache import Keys
from common.exceptions.errors import param_error
from common.validators import domain_allowed

from ..models import Config
from .definitions import DEFAULTS, GROUPS, PARAM_BY_KEY, PARAMS

CONFIG_TTL = 60 * 10


# ------------------------------------------------------------------ 读取
def _load_from_db() -> dict[str, Any]:
    rows = Config.objects.all().values_list("config_key", "config_value", "value_type")
    return {key: parse_value(value, value_type) for key, value, value_type in rows}


def get_configs() -> dict[str, Any]:
    """全部系统参数（已按类型解析）。参数表还没有数据时（首次部署、迁移之后）返回默认值。"""
    cached = cache.get(Keys.CONFIG)
    if isinstance(cached, dict) and cached:
        return cached
    try:
        values = _load_from_db()
    except Exception:  # 数据库暂时不可达：用默认值，不中断请求
        return dict(DEFAULTS)
    merged = dict(DEFAULTS)
    merged.update(values)
    cache.set(Keys.CONFIG, merged, CONFIG_TTL)
    return merged


def get_config(key: str, default: Any = None) -> Any:
    """读取一个参数；没有这个参数（或尚未初始化）时返回 default。"""
    values = get_configs()
    if key in values:
        return values[key]
    return DEFAULTS.get(key, default)


def invalidate() -> None:
    cache.delete(Keys.CONFIG)


def parse_value(raw: str, value_type: str) -> Any:
    """把库里的文本按 value_type 解析。"""
    import json

    if value_type == "int":
        try:
            return int(str(raw).strip())
        except (TypeError, ValueError):
            return 0
    if value_type == "bool":
        return str(raw).strip().lower() in ("1", "true", "yes", "on")
    if value_type == "json":
        try:
            return json.loads(raw) if raw not in (None, "") else []
        except ValueError:
            return []
    return "" if raw is None else str(raw)


def dump_value(value: Any, value_type: str) -> str:
    """按 value_type 序列化为库里的文本。"""
    import json

    if value_type == "bool":
        return "true" if value else "false"
    if value_type == "json":
        return json.dumps(value if value is not None else [], ensure_ascii=False)
    return str(value if value is not None else "")


# ------------------------------------------------------------------ 校验
def _is_covered(cidr: str, boundary: list[str]) -> bool:
    """cidr 是否完全落在 boundary 的某个网段内。"""
    try:
        net = ipaddress.ip_network(cidr, strict=False)
    except ValueError:
        return False
    for item in boundary:
        try:
            outer = ipaddress.ip_network(item, strict=False)
        except ValueError:
            continue
        if net.version == outer.version and net.subnet_of(outer):
            return True
    return False


def validate_value(param, value: Any, *, all_values: dict | None = None) -> Any:
    """按定义校验一个参数值，返回规范化后的值；不合法时抛出字段级参数错误。"""
    key = param.key
    if param.readonly:
        raise param_error(key, "只读参数不能修改") from None

    if param.type == "int":
        try:
            parsed = int(str(value).strip())
        except (TypeError, ValueError):
            raise param_error(key, "必须是整数") from None
        if param.minimum is not None and parsed < param.minimum:
            raise param_error(key, f"不能小于 {param.minimum}") from None
        if param.maximum is not None and parsed > param.maximum:
            raise param_error(key, f"不能大于 {param.maximum}") from None
        return parsed

    if param.type == "bool":
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("true", "1", "on", "yes"):
            return True
        if text in ("false", "0", "off", "no", ""):
            return False
        raise param_error(key, "必须是 true 或 false") from None

    if param.type == "json":
        if isinstance(value, str):
            import json

            try:
                value = json.loads(value)
            except ValueError:
                raise param_error(key, "必须是 JSON 数组") from None
        if not isinstance(value, list):
            raise param_error(key, "必须是 JSON 数组") from None
        if len(value) > 500:
            raise param_error(key, "数组元素过多") from None
        result = []
        for index, item in enumerate(value):
            text = str(item).strip()
            if not text or len(text) > 253:
                raise param_error(key, f"第 {index + 1} 项为空或过长") from None
            if param.kind == "cidr":
                try:
                    text = str(ipaddress.ip_network(text, strict=False))
                except ValueError:
                    raise param_error(key, f"第 {index + 1} 项不是合法的网段：{text}") from None
            elif param.kind == "domain":
                text = text.lower().lstrip("*.").rstrip(".")
                if not re.fullmatch(r"[a-z0-9](?:[a-z0-9.-]{0,251}[a-z0-9])?", text):
                    raise param_error(key, f"第 {index + 1} 项不是合法的域名后缀：{text}") from None
            elif param.kind == "path":
                text = text.lower()
                # 首字符允许下划线：平台保留路径 /_uamp 是这个参数的默认值，下面的 base 校验也要求
                # 任何保存值都必须包含它——正则不接受下划线的话，这个参数就一条都存不进去
                if not re.fullmatch(r"/[a-z0-9_][a-z0-9._/-]{0,62}", text):
                    raise param_error(key, f"第 {index + 1} 项不是合法的路径：{text}") from None
            if text not in result:
                result.append(text)
        if param.base:
            missing = [item for item in param.base if item.lower() not in result]
            if missing:
                raise param_error(key, "必须包含平台保留路径：" + "、".join(missing)) from None
        return result

    # string
    text = "" if value is None else str(value).strip()
    if len(text) > 2000:
        raise param_error(key, "内容过长") from None
    if param.choices and text not in param.choices:
        raise param_error(key, "取值只能是：" + "、".join(param.choices)) from None
    if param.pattern and not re.fullmatch(param.pattern, text):
        raise param_error(key, "格式不正确") from None
    if param.kind in ("url", "origin") and text:
        parts = urlsplit(text)
        if parts.scheme not in ("http", "https") or not parts.netloc:
            raise param_error(key, "必须是 http(s) 开头的完整地址") from None
        if param.kind == "origin" and (
            parts.scheme != "https" or parts.path not in ("", "/") or parts.query or parts.fragment
        ):
            raise param_error(key, "必须是 https:// 开头、不带路径的站点地址") from None
    return text


def _validate_cross(values: dict[str, Any]) -> None:
    """跨参数的约束与 Agent 硬边界（只能收紧，不能放宽）。"""
    from django.conf import settings

    hard_networks = list(getattr(settings, "NGINX_UPSTREAM_ALLOWLIST_HARD", []) or [])
    hard_domains = list(getattr(settings, "NGINX_UPSTREAM_DOMAIN_ALLOWLIST_HARD", []) or [])
    for cidr in values.get("nginx.upstream_allowlist", []):
        if not _is_covered(cidr, hard_networks):
            raise param_error("nginx.upstream_allowlist", f"网段 {cidr} 超出 Agent 的硬边界") from None
    for domain in values.get("nginx.upstream_domain_allowlist", []):
        if not domain_allowed(domain, hard_domains):
            raise param_error("nginx.upstream_domain_allowlist", f"域名后缀 {domain} 超出 Agent 的硬边界") from None
    default_minutes = values.get("session.default_duration_minutes")
    maximum = values.get("session.max_duration_minutes")
    if isinstance(default_minutes, int) and isinstance(maximum, int) and default_minutes > maximum:
        raise param_error("session.default_duration_minutes", "不能大于最大会话时长") from None


# ------------------------------------------------------------------ 保存
def set_configs(items: dict[str, Any]) -> list[dict]:
    """批量保存系统参数：逐项校验类型与取值范围，任何一项不合法则整批不保存。

    返回发生变化的项 [{config_key, old, new}]，供操作日志记录修改前后的值。
    """
    current = get_configs()
    unknown = [key for key in items if key not in PARAM_BY_KEY]
    if unknown:
        raise param_error(unknown[0], "未知的参数") from None
    normalized: dict[str, Any] = {}
    for key, value in items.items():
        param = PARAM_BY_KEY[key]
        normalized[key] = validate_value(param, value)
    merged = dict(current)
    merged.update(normalized)
    _validate_cross(merged)

    changes = []
    with transaction.atomic():
        for key, value in normalized.items():
            param = PARAM_BY_KEY[key]
            if current.get(key) == value:
                continue
            old = current.get(key)
            try:
                obj = Config.all_objects.get(config_key=key, is_deleted=False)
            except Config.DoesNotExist:
                obj = Config(
                    config_key=key,
                    group=param.group,
                    label=param.label,
                    value_type=param.type,
                    description=param.description,
                    is_builtin=True,
                    is_readonly=param.readonly,
                    sort=param.sort,
                )
            obj.config_value = dump_value(value, param.type)
            obj.value_type = param.type
            obj.is_readonly = param.readonly
            obj.save()
            changes.append({"config_key": key, "old": old, "new": value})
    invalidate()
    return changes


def ensure_defaults() -> list[str]:
    """把目录里的参数幂等写入数据库（内置参数不可删除）。返回新建的参数名。"""
    existing = set(Config.all_objects.values_list("config_key", flat=True))
    created = []
    for param in PARAMS:
        if param.key in existing:
            continue
        obj = Config(
            config_key=param.key,
            config_value=dump_value(param.default, param.type),
            value_type=param.type,
            group=param.group,
            label=param.label,
            description=param.description,
            is_builtin=True,
            is_readonly=param.readonly,
            sort=param.sort,
        )
        try:
            with transaction.atomic():
                obj.save()
            created.append(param.key)
        except IntegrityError:
            continue  # 并发执行时已被写入
    invalidate()
    return created


# ------------------------------------------------------------------ 展示
def grouped_for_api() -> list[dict]:
    """按分组返回全部参数（含类型、说明、是否只读），供"系统参数"页展示。"""
    values = get_configs()
    groups = []
    for group, label in GROUPS:
        params = [p for p in PARAMS if p.group == group]
        if not params:
            continue
        items = []
        for param in params:
            items.append(
                {
                    "config_key": param.key,
                    "config_value": values.get(param.key, param.default),
                    "value_type": param.type,
                    "group": param.group,
                    "label": param.label,
                    "description": param.description,
                    "is_builtin": param.builtin,
                    "is_readonly": param.readonly,
                    "sort": param.sort,
                    "default": param.default,
                }
            )
        groups.append({"group": group, "label": label, "items": items})
    return groups


__all__ = [
    "PARAMS",
    "PARAM_BY_KEY",
    "ensure_defaults",
    "get_config",
    "get_configs",
    "grouped_for_api",
    "invalidate",
    "parse_value",
    "set_configs",
]
