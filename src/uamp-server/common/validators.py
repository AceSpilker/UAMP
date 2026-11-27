"""入参校验器：路径、主机、端口、网段、请求头、回跳地址。

代理规则与 Nginx 配置的安全性依赖白名单校验，规则集中在这里。保存规则、生成配置两处使用同一套规则，
Agent 侧对收到的内容独立再校验一遍（规则相同，实现在 Agent 自己的工程里）。
"""
from __future__ import annotations

import ipaddress
import re
import socket

from .exceptions.errors import (
    PARAM_INVALID,
    TARGET_NOT_ALLOWED,
    BizError,
)

ACCESS_PATH_RE = re.compile(r"^/[a-z0-9][a-z0-9-]{0,61}$")          # 单段、小写；全长不超过 63（含开头的 /）
# 平台保留路径：门户、后台、接口、静态资源与探针，应用不可使用
DEFAULT_RESERVED_PATHS = (
    "/admin", "/portal", "/static", "/api", "/_uamp", "/healthz", "/readyz", "/favicon.ico", "/robots.txt",
)
HOSTNAME_RE = re.compile(r"^(?=.{1,253}$)[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$")
LABEL_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?$")
# 不允许作为转发目标的地址：云厂商元数据接口、组播、未指定地址
FORBIDDEN_NETWORKS = tuple(
    ipaddress.ip_network(n) for n in ("169.254.0.0/16", "224.0.0.0/4", "240.0.0.0/4", "0.0.0.0/8", "255.255.255.255/32")
)
# 保留的请求头：由规则模板固定生成，或会破坏代理结构，不允许在"附加请求头"里出现
RESERVED_HEADER_NAMES = {
    "host", "cookie", "connection", "upgrade", "content-length", "transfer-encoding", "te", "keep-alive",
    "proxy-authenticate", "proxy-authorization", "trailer", "translate", "via", "x-forwarded-for",
    "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "expect",
}
HEADER_NAME_RE = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]{1,128}$")
REDIRECT_RE = re.compile(r"^/(?![/\\])")
REDIRECT_FORBIDDEN_RE = re.compile(r"[\\\u0000-\u001f\u007f]")


def ip_in_ranges(ip: str, ranges) -> bool:
    """IP 是否落在任一网段（CIDR 或单个地址）内。无效的网段配置被忽略。"""
    if not ip:
        return False
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for item in ranges or ():
        item = str(item).strip()
        if not item:
            continue
        try:
            network = ipaddress.ip_network(item, strict=False)
        except ValueError:
            continue
        if addr.version == network.version and addr in network:
            return True
    return False


def normalize_ip(raw: str) -> str | None:
    """去掉 IPv6 的方括号与端口，返回标准写法的 IP；不是 IP 时返回 None。"""
    value = (raw or "").strip()
    if value.startswith("[") and "]" in value:
        value = value[1:value.index("]")]
    try:
        return str(ipaddress.ip_address(value))
    except ValueError:
        return None


# 访问路径的权威校验在 apps/proxy/services/conflicts.py::validate_path
# （严格版：区分大小写、拒绝连字符结尾，与 RULE-001/002 完全一致）；common 层不再保留一份宽松副本。


def validate_host(host: str) -> str:
    """目标主机：IPv4、域名（RFC 1123，含不带点的容器名）或方括号 IPv6。不接受用户名密码、端口、路径。"""
    value = str(host or "").strip()
    if not value or len(value) > 255:
        raise BizError(PARAM_INVALID, errors=[("target_host", "目标地址不能为空且不超过 255 个字符")]) from None
    if value.startswith("["):
        inner = value[1:-1] if value.endswith("]") else ""
        try:
            ipaddress.IPv6Address(inner)
        except ValueError:
            raise BizError(PARAM_INVALID, errors=[("target_host", "IPv6 地址须写成方括号形式")]) from None
        return f"[{ipaddress.IPv6Address(inner)}]"
    if any(ch in value for ch in "/?#@: "):
        raise BizError(
            PARAM_INVALID, errors=[("target_host", "目标地址只填主机名或 IP，不包含协议、端口与路径")]
        ) from None
    if re.fullmatch(r"[0-9.]+", value):
        try:
            return str(ipaddress.IPv4Address(value))
        except ValueError:
            raise BizError(PARAM_INVALID, errors=[("target_host", "IPv4 地址格式不正确")]) from None
    if not HOSTNAME_RE.fullmatch(value) or not all(LABEL_RE.fullmatch(label) for label in value.split(".")):
        raise BizError(PARAM_INVALID, errors=[("target_host", "域名格式不正确")]) from None
    return value.lower()


def validate_port(value, field: str = "target_port") -> int:
    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        raise BizError(PARAM_INVALID, errors=[(field, "端口必须是整数")]) from None
    if not 1 <= port <= 65535:
        raise BizError(PARAM_INVALID, errors=[(field, "端口范围 1–65535")]) from None
    return port


def validate_timeout(value, field: str, default: int = None, maximum: int = 3600) -> int | None:
    if value is None or value == "":
        return default
    try:
        seconds = int(str(value).strip())
    except (TypeError, ValueError):
        raise BizError(PARAM_INVALID, errors=[(field, "超时必须是整数（秒）")]) from None
    if not 1 <= seconds <= maximum:
        raise BizError(PARAM_INVALID, errors=[(field, f"超时范围 1–{maximum} 秒")]) from None
    return seconds


def validate_target_path(path: str | None) -> str:
    """目标服务路径：以 / 开头和结尾，默认 /，仅含字母、数字、-、_（零个或多个目录段）。"""
    value = "/" if path is None or path == "" else str(path).strip()
    if not re.fullmatch(r"/(?:[A-Za-z0-9_-]+/)*", value) or len(value) > 256:
        raise BizError(
            PARAM_INVALID,
            errors=[("target_path", "目标路径须以 / 开头和结尾，仅含字母、数字、- 与 _，如 / 或 /app/")],
        ) from None
    return value


def resolve_host(host: str) -> list[str]:
    """解析域名得到全部 IP（去重）。IP 字面量直接返回；解析失败抛 socket.gaierror。"""
    value = host.strip()
    if value.startswith("[") and value.endswith("]"):
        return [str(ipaddress.IPv6Address(value[1:-1]))]
    try:
        return [str(ipaddress.ip_address(value))]
    except ValueError:
        pass
    infos = socket.getaddrinfo(value, None, proto=socket.IPPROTO_TCP)
    seen: list[str] = []
    for info in infos:
        ip = str(ipaddress.ip_address(info[4][0]))
        if ip not in seen:
            seen.append(ip)
    return seen


def is_forbidden_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return True
    if addr.is_link_local or addr.is_multicast or addr.is_unspecified or addr.is_reserved:
        return True
    return any(addr.version == net.version and addr in net for net in FORBIDDEN_NETWORKS)


def domain_allowed(host: str, domain_allowlist) -> bool:
    """域名是否命中后缀白名单：a.b 同时匹配 a.b 与 *.a.b；不带点的条目匹配容器名。"""
    value = host.lower().strip()
    for item in domain_allowlist or ():
        suffix = str(item).strip().lower().lstrip("*.").rstrip(".")
        if not suffix:
            continue
        if value == suffix or value.endswith("." + suffix):
            return True
    return False


def _self_match(host: str, ips: list[str], port: int, self_targets) -> bool:
    """目标是否就是平台自己的入口地址（会形成 Nginx 把请求代理给自己的循环）。"""
    for entry in self_targets or ():
        entry = str(entry).strip().lower()
        if not entry:
            continue
        entry_host, _, entry_port = entry.rpartition(":")
        if not entry_host:
            entry_host, entry_port = entry, ""
        entry_host = entry_host.strip("[]")
        same_port = not entry_port or str(port) == entry_port
        if not same_port:
            continue
        if entry_host == host.lower().strip("[]"):
            return True
        try:
            entry_ips = {str(ipaddress.ip_address(entry_host))}
        except ValueError:
            try:
                entry_ips = set(resolve_host(entry_host))
            except (socket.gaierror, OSError):
                continue
        if entry_ips & set(ips):
            return True
    return False


def validate_target(
    scheme: str,
    host: str,
    port: int,
    *,
    allowlist,
    domain_allowlist=(),
    self_targets=(),
    resolve: bool = True,
) -> list[str]:
    """目标地址校验（与 Agent 侧规则相同，这里多了域名解析）。

    - 协议只能是 http / https；
    - IP 目标必须落在允许网段内；域名目标必须命中域名后缀白名单，并且解析出的全部 IP 都在允许网段内；
    - 始终禁止链路本地、组播与未指定地址；禁止指向平台自身的入口地址。
    返回解析出的全部 IP。不通过时抛 BizError(30005)。
    """
    if scheme not in ("http", "https"):
        raise BizError(PARAM_INVALID, errors=[("target_scheme", "协议只能是 http 或 https")]) from None
    host = validate_host(host)
    port = validate_port(port)
    is_ip = host.startswith("[") or re.fullmatch(r"[0-9.]+", host) is not None
    if not is_ip and not domain_allowed(host, domain_allowlist):
        raise BizError(TARGET_NOT_ALLOWED, detail=f"域名目标 {host} 不在允许的域名后缀白名单内") from None
    if not resolve:
        return []
    try:
        ips = resolve_host(host)
    except (socket.gaierror, OSError) as exc:
        raise BizError(TARGET_NOT_ALLOWED, detail=f"目标地址 {host} 无法解析") from exc
    if not ips:
        raise BizError(TARGET_NOT_ALLOWED, detail=f"目标地址 {host} 无法解析") from None
    for ip in ips:
        if is_forbidden_ip(ip):
            raise BizError(TARGET_NOT_ALLOWED, detail="目标地址不能是链路本地、组播或未指定地址") from None
        if not ip_in_ranges(ip, allowlist):
            raise BizError(TARGET_NOT_ALLOWED, detail=f"目标地址 {ip} 不在允许网段内") from None
    if _self_match(host, ips, port, self_targets):
        raise BizError(TARGET_NOT_ALLOWED, detail="目标地址不能指向平台自身的入口地址") from None
    return ips


def validate_extra_headers(items, maximum: int = 20) -> list[dict]:
    """附加请求头：最多 20 项；名称合法且不在保留列表内；值为单行可打印 ASCII，不含会改变指令结构的字符。"""
    if items is None or items == "":
        return []
    if isinstance(items, str):
        raise BizError(PARAM_INVALID, errors=[("extra_headers", "请求头须是 [{name, value}] 数组")]) from None
    if not isinstance(items, (list, tuple)):
        raise BizError(PARAM_INVALID, errors=[("extra_headers", "请求头须是 [{name, value}] 数组")]) from None
    if len(items) > maximum:
        raise BizError(PARAM_INVALID, errors=[("extra_headers", f"请求头最多 {maximum} 项")]) from None
    result = []
    seen = set()
    for index, item in enumerate(items):
        field = f"extra_headers.{index}"
        if not isinstance(item, dict):
            raise BizError(PARAM_INVALID, errors=[(field, "请求头须是 {name, value} 对象")]) from None
        name = str(item.get("name", "")).strip()
        value = item.get("value")
        if not HEADER_NAME_RE.fullmatch(name) or name.lower() in RESERVED_HEADER_NAMES:
            raise BizError(PARAM_INVALID, errors=[(f"{field}.name", f"请求头名称 {name or '(空)'} 不允许")]) from None
        if name.lower() in seen:
            raise BizError(PARAM_INVALID, errors=[(f"{field}.name", f"请求头 {name} 重复")]) from None
        seen.add(name.lower())
        text = "" if value is None else str(value)
        if len(text) > 1024:
            raise BizError(PARAM_INVALID, errors=[(f"{field}.value", "请求头的值不超过 1024 个字符")]) from None
        if re.search(r"[\x00-\x1f\x7f\";#\\{}]", text):
            raise BizError(
                PARAM_INVALID,
                errors=[(f"{field}.value", "请求头的值只能是单行文本，不能含引号、分号、井号、反斜杠与花括号")],
            ) from None
        result.append({"name": name, "value": text})
    return result


def validate_redirect(raw) -> str | None:
    """回跳地址：必须是以单个 / 开头的站内路径，防止被利用为开放重定向。"""
    if not raw or not isinstance(raw, str):
        return None
    value = raw.strip()
    if len(value) > 2048 or not REDIRECT_RE.match(value) or REDIRECT_FORBIDDEN_RE.search(value):
        return None
    return value
