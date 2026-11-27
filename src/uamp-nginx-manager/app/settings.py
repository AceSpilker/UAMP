"""配置项：全部来自环境变量，导入时读取并校验。

任何一项不合法都直接拒绝启动（ConfigError）：Agent 是安全边界，带着错误配置运行比不运行更危险。
所有路径都要求是绝对路径。文件写到哪、从哪读备份、执行哪个程序只由这里决定，请求里不携带任何路径。
模块级常量在运行期不变；各模块一律写 settings.XXX 到使用时再取，测试因此可以把路径指到临时目录。
"""

import ipaddress
import os
import re
from pathlib import Path

DEFAULT_UPSTREAM_ALLOWLIST = "10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8"
TOKEN_MIN_BYTES = 32

Network = ipaddress.IPv4Network | ipaddress.IPv6Network


class ConfigError(Exception):
    """配置项不合法：Agent 拒绝启动。"""


def _text(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def _path(name: str, raw: str) -> Path:
    path = Path(raw)
    if not path.is_absolute():
        raise ConfigError(f"{name} 必须是绝对路径: {raw!r}")
    return path


def _token(raw: str) -> str:
    if not raw:
        raise ConfigError("UAMP_AGENT_TOKEN 必填：与 Django 共享的令牌")
    if len(raw.encode()) < TOKEN_MIN_BYTES:
        raise ConfigError(f"UAMP_AGENT_TOKEN 至少 {TOKEN_MIN_BYTES} 字节随机值")
    return raw


def _int(name: str, raw: str, minimum: int) -> int:
    try:
        value = int(raw)
    except ValueError:
        raise ConfigError(f"{name} 必须是整数: {raw!r}") from None
    if value < minimum:
        raise ConfigError(f"{name} 不能小于 {minimum}: {raw!r}")
    return value


def _socket_gid(raw: str) -> int | None:
    raw = raw.strip()
    if not raw:
        return None
    return _int("UAMP_AGENT_SOCKET_GID", raw, 0)


def _always_denied(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    return address.is_link_local or address.is_multicast or address.is_unspecified


def _networks(name: str, raw: str) -> tuple[Network, ...]:
    """解析允许网段。整段都是"始终禁止"的网段（链路本地、组播、未指定）直接报错：写进来也不会生效。"""
    found: list[Network] = []
    for entry in raw.split(","):
        item = entry.strip()
        if not item:
            continue
        try:
            network = ipaddress.ip_network(item, strict=False)
        except ValueError:
            raise ConfigError(f"{name} 中有无法解析的网段: {item!r}") from None
        if _always_denied(network.network_address) and _always_denied(network.broadcast_address):
            raise ConfigError(f"{name} 中的 {item} 整段都是始终禁止的地址（链路本地、组播、未指定）")
        found.append(network)
    return tuple(found)


# 域名后缀：不带点的容器名（data-app）或多级域名（corp.local）；条目前的点可有可无
_DOMAIN_ENTRY_RE = re.compile(r"[a-z0-9](?:[a-z0-9_-]*[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9_-]*[a-z0-9])?)*")


def _domains(name: str, raw: str) -> tuple[str, ...]:
    found: list[str] = []
    for item in raw.split(","):
        entry = item.strip().lower().lstrip(".")
        if not entry:
            continue
        if len(entry) > 253 or not _DOMAIN_ENTRY_RE.fullmatch(entry):
            raise ConfigError(f"{name} 中有无法识别的域名后缀: {item!r}")
        if entry not in found:
            found.append(entry)
    return tuple(found)


AGENT_TOKEN: str = _token(_text("UAMP_AGENT_TOKEN"))
AGENT_SOCKET: Path = _path("UAMP_AGENT_SOCKET", _text("UAMP_AGENT_SOCKET", "/run/uamp-agent/agent.sock"))
AGENT_SOCKET_GID: int | None = _socket_gid(_text("UAMP_AGENT_SOCKET_GID"))
NGINX_BIN: Path = _path("UAMP_NGINX_BIN", _text("UAMP_NGINX_BIN", "/usr/sbin/nginx"))
NGINX_ETC: Path = _path("UAMP_NGINX_ETC", _text("UAMP_NGINX_ETC", "/etc/nginx"))
FRAGMENT_PATH: Path = _path("UAMP_FRAGMENT_PATH", _text("UAMP_FRAGMENT_PATH", "/etc/nginx/uamp/uamp.conf"))
PID_FILE: Path = _path("UAMP_NGINX_PID_FILE", _text("UAMP_NGINX_PID_FILE", "/run/uamp/nginx.pid"))
ERROR_LOG: Path = _path("UAMP_NGINX_ERROR_LOG", _text("UAMP_NGINX_ERROR_LOG", "/var/log/uamp/error.log"))
STATE_DIR: Path = _path("UAMP_STATE_DIR", _text("UAMP_STATE_DIR", "/var/lib/uamp-nginx-manager"))
# 未设置时取默认的私有地址段与回环地址；设置成空串表示不允许任何 IP 目标
UPSTREAM_ALLOWLIST: tuple[Network, ...] = _networks(
    "UAMP_UPSTREAM_ALLOWLIST", _text("UAMP_UPSTREAM_ALLOWLIST", DEFAULT_UPSTREAM_ALLOWLIST)
)
# 为空 = 不允许域名目标
UPSTREAM_DOMAIN_ALLOWLIST: tuple[str, ...] = _domains(
    "UAMP_UPSTREAM_DOMAIN_ALLOWLIST", _text("UAMP_UPSTREAM_DOMAIN_ALLOWLIST")
)
MAX_CONTENT_BYTES: int = _int("UAMP_MAX_CONTENT_BYTES", _text("UAMP_MAX_CONTENT_BYTES", "1048576"), 1)
HISTORY_KEEP: int = _int("UAMP_HISTORY_KEEP", _text("UAMP_HISTORY_KEEP", "50"), 1)
TZ: str = _text("TZ")

if not FRAGMENT_PATH.is_relative_to(NGINX_ETC):
    raise ConfigError(
        "UAMP_FRAGMENT_PATH 必须位于 UAMP_NGINX_ETC 之内：暂存校验靠这一点把候选片段放进配置树的副本"
    )
