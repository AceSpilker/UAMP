"""后台守卫：后台接口的 IP 白名单 / 黑名单，平台接口的 IP 黑名单，以及登录、验证等接口的 Origin 校验。

- security.ip_blocklist：命中的 IP 不能访问平台的任何接口。
- security.admin_ip_allowlist：后台接口只对这些网段开放；为空表示不限制。
- Origin 校验：验证、退出接口靠 Origin 校验防止第三方页面诱导用户的浏览器提交请求
  （这两个接口没有 CSRF 令牌）；后台登录另有 CSRF 检查，这里再做一次，双保险。
"""
from __future__ import annotations

from django.conf import settings

from ..exceptions.errors import ADMIN_IP_DENIED, CSRF_FAILED, IP_BLOCKED, BizError
from ..utils.client import get_client_ip
from ..validators import ip_in_ranges

ADMIN_PREFIXES = ("/api/v1/admin/", "/api/v1/manage/")
PORTAL_PREFIX = "/api/v1/portal/"
# 非安全方法必须校验 Origin 的接口（不含结尾斜杠）
ORIGIN_CHECKED = (
    "/api/v1/portal/verify",
    "/api/v1/portal/logout",
    "/api/v1/admin/auth/login",
    "/api/v1/admin/auth/logout",
)
SAFE_METHODS = ("GET", "HEAD", "OPTIONS")


def _configs() -> dict:
    """读取系统参数（整包缓存）。公共层不直接依赖业务模块：在调用时才导入。"""
    try:
        from apps.system.services import get_configs

        return get_configs()
    except Exception:                     # 参数还没初始化（首次部署）：按默认值处理
        return {}


def origin_allowed(request) -> bool:
    """Origin 必须与平台域名一致。Nginx 转发时 Host 带端口，所以也接受"协议://当前请求的主机名"。"""
    origin = (request.headers.get("Origin") or "").strip().rstrip("/").lower()
    if not origin:
        return False
    allowed = {settings.PLATFORM_ORIGIN.rstrip("/").lower()}
    allowed.add(f"{request.scheme}://{request.get_host()}".lower())
    return origin in allowed


class AdminGuardMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            return self._guard(request)
        except BizError as exc:
            # 中间件阶段抛的异常不在 DRF 的异常处理范围内：就地收敛成统一响应体，
            # 否则 Django 会把它变成 500（缺 Origin / 命中黑名单时应当是文档里的 403）。
            from ..responses.json import fail

            return fail(exc.code, exc.message, exc.data, exc.http_status)

    def _guard(self, request):
        path = request.path_info
        if not path.startswith("/api/v1/"):
            return self.get_response(request)

        normalized = path.rstrip("/")
        if request.method not in SAFE_METHODS and normalized in ORIGIN_CHECKED and not origin_allowed(request):
            code = CSRF_FAILED if normalized.startswith("/api/v1/admin/") else IP_BLOCKED
            raise BizError(code, message="请求来源不被允许", status=403)

        configs = _configs()
        ip = get_client_ip(request)
        if ip_in_ranges(ip, configs.get("security.ip_blocklist") or []):
            if path.startswith(ADMIN_PREFIXES):
                raise BizError(ADMIN_IP_DENIED)
            if path.startswith(PORTAL_PREFIX):
                raise BizError(IP_BLOCKED)

        if path.startswith(ADMIN_PREFIXES):
            allowlist = configs.get("security.admin_ip_allowlist") or []
            if allowlist and not ip_in_ranges(ip, allowlist):
                raise BizError(ADMIN_IP_DENIED)

        return self.get_response(request)
