"""连通性预检：对代理目标做一次 TCP 连接与 HTTP 探测。

nginx -t 只能发现语法错误与无法解析的域名，发现不了"地址通但服务没起"；预检用于提前给出警告，
结果只用于提示，不阻止保存与发布。
连接固定打到校验时解析出的 IP：校验与连接之间解析结果被换掉（DNS 重绑定）也不会连到白名单之外的地址。
"""
from __future__ import annotations

import ipaddress
import re
import socket
import time

import httpx

from common.exceptions.errors import PARAM_INVALID, BizError
from common.validators import (
    domain_allowed,
    ip_in_ranges,
    is_forbidden_ip,
    resolve_host,
    validate_host,
    validate_port,
    validate_target,
    validate_target_path,
)

PRECHECK_TIMEOUT = 3.0
USER_AGENT = "UAMP-Precheck/1.1"


def _url_host(ip: str) -> str:
    """IPv6 字面量在 URL 里要写成方括号形式。"""
    return f"[{ip}]" if ":" in ip else ip


def _is_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def target_settings() -> tuple[list[str], list[str], list[str]]:
    """目标地址校验用的三份名单：允许网段、域名后缀白名单、平台自身地址。"""
    from .config import platform_self_targets, upstream_allowlists

    allowlist, domain_allowlist = upstream_allowlists()
    return allowlist, domain_allowlist, platform_self_targets()


def validate_rule_target(scheme: str, host: str, port: int) -> tuple[str, str, int, list[str]]:
    """目标地址三层校验（格式、网段、域名后缀）与禁止项，不通过抛 BizError(10001 / 30005)。

    返回 (规范化协议, 规范化主机, 端口, 解析出的全部 IP)。
    """
    if scheme not in ("http", "https"):
        raise BizError(PARAM_INVALID, errors=[("target_scheme", "协议只能是 http 或 https")]) from None
    host = validate_host(host)
    port = validate_port(port, "target_port")
    allowlist, domain_allowlist, self_targets = target_settings()
    ips = validate_target(
        scheme, host, port, allowlist=allowlist, domain_allowlist=domain_allowlist, self_targets=self_targets,
    )
    return scheme, host, port, ips


def check_target(scheme: str, host: str, port: int, path: str = "/", *, timeout: float = PRECHECK_TIMEOUT) -> dict:
    """直接探测一个目标，不校验白名单——调用方必须先通过 validate_rule_target。

    先建 TCP 连接（区分"连接被拒绝 / 超时"），再发一次 HTTP GET；任何状态码都算可达（4xx、5xx 也是服务在应答）。
    永不抛异常，结果一律写在返回值里：{reachable, status_code, latency_ms, error}。
    """
    result: dict = {"reachable": False, "status_code": None, "latency_ms": None, "error": None}
    host = str(host or "").strip()
    port, path = int(port), path or "/"
    try:
        ips = resolve_host(host)
    except (socket.gaierror, OSError, ValueError) as exc:
        result["error"] = f"目标地址 {host} 无法解析：{exc}"[:200]
        return result
    ip = ips[0]
    try:
        with socket.create_connection((ip, port), timeout=timeout):
            pass
    except OSError as exc:
        result["error"] = _describe(exc)
        return result

    url = f"{scheme}://{_url_host(ip)}:{port}{path}"
    headers = {"Host": f"{host}:{port}", "User-Agent": USER_AGENT, "Accept": "*/*"}
    # 通过 IP 连接时补上 SNI：按虚拟主机分流的 HTTPS 服务需要它
    extensions = {"sni_hostname": host} if scheme == "https" and not _is_ip(host) else None
    started = time.perf_counter()
    try:
        # 不校验上游证书：与 Nginx 代理时的做法一致（目标常用自签名证书）
        with httpx.Client(
            verify=False, trust_env=False, follow_redirects=False, timeout=httpx.Timeout(timeout, connect=timeout),
        ) as client:
            response = client.get(url, headers=headers, extensions=extensions)
    except httpx.HTTPError as exc:
        result["error"] = _describe(exc)
        return result
    latency_ms = int((time.perf_counter() - started) * 1000)
    result.update(reachable=True, status_code=response.status_code, latency_ms=latency_ms)
    return result


def precheck_target(target_scheme: str, target_host: str, target_port: int, target_path: str, *,
                    validate: bool = True) -> dict:
    """连通性预检：{reachable, status_code, latency_ms, error}。

    validate=True（默认）先做目标地址校验，不在允许范围时抛 BizError(30005)——接口直接收管理员填的地址，
    必须先限定在白名单内再发起连接。保存之后的补做检查传 validate=False，那时目标刚刚校验过，
    结果只作提示，不能因为一次解析抖动让已经保存成功的请求报错。
    """
    scheme, host, port = str(target_scheme or "").strip().lower(), str(target_host or "").strip(), target_port
    path = validate_target_path(target_path or "/")
    if validate:
        scheme, host, port, _ = validate_rule_target(scheme, host, port)
    return check_target(scheme, host, port, path)


def target_host_status(host: str) -> tuple[bool, str]:
    """只按主机判断目标是否在允许范围内（表单的实时检测只带了主机，没有协议与端口）。

    格式、域名后缀白名单、解析出的全部 IP 是否落在允许网段内、禁止项；不含"平台自身入口地址"（要看端口）。
    返回 (是否允许, 不允许的原因)。
    """
    try:
        value = validate_host(host)
    except BizError as exc:
        return False, "；".join(item["message"] for item in (exc.data or {}).get("errors", [])) or exc.message
    allowlist, domain_allowlist, _ = target_settings()
    is_ip = value.startswith("[") or re.fullmatch(r"[0-9.]+", value) is not None
    if not is_ip and not domain_allowed(value, domain_allowlist):
        return False, f"域名目标 {value} 不在允许的域名后缀白名单内"
    try:
        ips = resolve_host(value)
    except (socket.gaierror, OSError):
        return False, f"目标地址 {value} 无法解析"
    for ip in ips:
        if is_forbidden_ip(ip):
            return False, "目标地址不能是链路本地、组播或未指定地址"
        if not ip_in_ranges(ip, allowlist):
            return False, f"目标地址 {ip} 不在允许网段内"
    return True, ""


def _describe(exc: Exception) -> str:
    """把连接异常翻译成管理员看得懂的一句话。"""
    if isinstance(exc, (TimeoutError, socket.timeout, httpx.TimeoutException)):
        return f"连接超时（{int(PRECHECK_TIMEOUT)} 秒）"
    if isinstance(exc, ConnectionRefusedError):
        return "connection refused"
    if isinstance(exc, httpx.ConnectError):
        return f"连接失败：{exc}"
    return f"{type(exc).__name__}: {exc}"[:200]


__all__ = [
    "PRECHECK_TIMEOUT",
    "check_target",
    "precheck_target",
    "target_host_status",
    "target_settings",
    "validate_rule_target",
]
