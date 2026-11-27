"""客户端信息：来源 IP、User-Agent 与设备摘要。"""
from __future__ import annotations

import re

from django.conf import settings

from ..validators import ip_in_ranges, normalize_ip

UA_MAX = 512
DEVICE_MAX = 128

_OS_PATTERNS = (
    ("Windows NT 10.0", "Windows 10"),
    ("Windows NT 11.0", "Windows 11"),
    ("Windows", "Windows"),
    ("iPhone", "iOS"),
    ("iPad", "iPadOS"),
    ("Mac OS X", "macOS"),
    ("Android", "Android"),
    ("CrOS", "ChromeOS"),
    ("Linux", "Linux"),
    ("HarmonyOS", "HarmonyOS"),
    ("OpenHarmony", "HarmonyOS"),
)
_BROWSER_PATTERNS = (
    ("MicroMessenger", "微信"),
    ("Edg/", "Edge"),
    ("OPR/", "Opera"),
    ("Firefox/", "Firefox"),
    ("Chrome/", "Chrome"),
    ("Safari/", "Safari"),
)


def get_client_ip(request) -> str:
    """客户端 IP：经 Nginx 转发时取它设置的 X-Real-IP，否则取直连地址。

    X-Real-IP 只在直连地址是 Nginx 所在网段（或本机）时才可信：客户端自带的同名请求头
    会被 Nginx 用 $remote_addr 覆盖，但绕过 Nginx 直连后端时它可以是任意值。
    """
    remote = (request.META.get("REMOTE_ADDR") or "").strip()
    forwarded = (request.headers.get("X-Real-IP") or "").strip()
    trusted = remote in ("127.0.0.1", "::1") or ip_in_ranges(remote, getattr(settings, "NGINX_INTERNAL_CIDRS", ()))
    if forwarded and trusted:
        candidate = forwarded.split(",")[0].strip()
        ip = normalize_ip(candidate)
        if ip:
            return ip
    ip = normalize_ip(remote)
    return ip or remote[:64]


def get_user_agent(request) -> str:
    ua = request.headers.get("User-Agent") or ""
    return ua[:UA_MAX]


def parse_device(user_agent: str) -> str:
    """把 User-Agent 解析成"浏览器 大版本 / 操作系统"的摘要，如 Chrome 131 / macOS。"""
    ua = user_agent or ""
    browser = ""
    for pattern, name in _BROWSER_PATTERNS:
        index = ua.find(pattern)
        if index < 0:
            continue
        rest = ua[index + len(pattern):]
        if pattern == "Safari/" and "Chrome/" in ua:
            continue                           # Chrome 的 UA 里也带 Safari
        major = re.match(r"(\d+)", rest)
        browser = f"{name} {major.group(1)}" if major else name
        break
    os_name = ""
    for pattern, name in _OS_PATTERNS:
        if pattern in ua:
            os_name = name
            break
    if "MicroMessenger" in ua and "微信" not in browser:
        browser = "微信" + (f" {browser}" if browser else "")
    parts = [p for p in (browser, os_name) if p]
    return (" / ".join(parts) or "未知设备")[:DEVICE_MAX]
