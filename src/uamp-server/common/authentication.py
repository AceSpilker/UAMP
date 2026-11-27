"""DRF 认证类：后台会话认证（含 CSRF 校验）与匿名接口的 CSRF 校验。

- 身份凭据只在 HttpOnly Cookie 中；请求头不携带任何令牌。
- 管理接口与认证接口的非 GET 请求必须带 X-CSRFToken 请求头，且 Origin 必须是平台域名
  （Origin 校验由 Django 的 CSRF 检查一并完成，依据 CSRF_TRUSTED_ORIGINS）。
- 修改密码、重置密码、停用管理员之后，该管理员的其他会话立即失效：每个会话记住签发时的"纪元"，
  纪元一变，旧会话在下一次请求即被视为未登录。
"""
import secrets

from django.contrib.auth.models import AnonymousUser
from django.middleware.csrf import CsrfViewMiddleware
from rest_framework.authentication import BaseAuthentication, SessionAuthentication

from . import cache
from .cache import Keys
from .context import set_admin_id
from .exceptions.errors import CSRF_FAILED, BizError

EPOCH_TTL = 60 * 60 * 24 * 90          # 纪元键的存活时间（每次登录时刷新）


class _CsrfCheck(CsrfViewMiddleware):
    """只做检查、不生成响应：与 DRF 的 SessionAuthentication 做法一致。"""

    def _reject(self, request, reason):
        return reason


def check_csrf(request) -> str | None:
    """返回 None 表示通过，否则返回失败原因。"""
    check = _CsrfCheck(lambda req: None)
    check.process_request(request)                    # 把 Cookie 里的令牌取到 request.META
    return check.process_view(request, None, (), {})


def enforce_csrf(request) -> None:
    reason = check_csrf(request)
    if reason:
        raise BizError(CSRF_FAILED)


def current_epoch(admin_id: int) -> str | None:
    """管理员当前的会话纪元；键不存在（被淘汰）时返回 None，此时所有旧会话都失效，重新登录即可。"""
    return cache.get(Keys.admin_epoch(admin_id))


def new_epoch(admin_id: int) -> str:
    """换一个纪元：该管理员已有的全部会话随即失效。"""
    epoch = secrets.token_hex(16)
    cache.set(Keys.admin_epoch(admin_id), epoch, EPOCH_TTL, strict=True)
    return epoch


def bind_epoch(request, admin_id: int) -> None:
    """登录成功时调用：会话记住当前纪元；纪元不存在则新建。"""
    epoch = current_epoch(admin_id) or new_epoch(admin_id)
    cache.set(Keys.admin_epoch(admin_id), epoch, EPOCH_TTL)      # 续期
    request.session["epoch"] = epoch


def epoch_ok(request, admin_id: int) -> bool:
    epoch = request.session.get("epoch")
    return bool(epoch) and epoch == current_epoch(admin_id)


class AdminSessionAuthentication(SessionAuthentication):
    """后台会话认证。未登录时返回 None，由权限类给出 401（而不是 DRF 默认的 403）。"""

    def authenticate(self, request):
        http_request = request._request
        user = getattr(http_request, "user", None)
        if not user or not getattr(user, "pk", None) or user.is_anonymous:
            return None
        if not user.is_active or not epoch_ok(http_request, user.pk):
            # 已停用，或纪元已变（改密、重置、停用）：清掉这个会话，按未登录处理
            http_request.session.flush()
            http_request.user = AnonymousUser()
            return None
        self.enforce_csrf(request)
        set_admin_id(user.pk)                         # 模型保存时据此填写创建人、更新人
        return (user, None)

    def authenticate_header(self, request):
        return None

    def enforce_csrf(self, request):
        if getattr(request, "_dont_enforce_csrf_checks", False):
            return
        enforce_csrf(request._request)


class AnonymousCsrfAuthentication(BaseAuthentication):
    """匿名接口（登录）的非安全方法同样要求 CSRF 令牌：DRF 只对已认证的请求做 CSRF 检查。"""

    def authenticate(self, request):
        if request.method not in ("GET", "HEAD", "OPTIONS") and not getattr(
            request, "_dont_enforce_csrf_checks", False
        ):
            enforce_csrf(request._request)
        return

    def authenticate_header(self, request):
        return None
