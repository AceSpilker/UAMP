"""限流：验证失败计数、登录失败计数、接口访问频率。计数保存在 Redis。

验证与后台登录依赖 Redis 里的失败计数：Redis 不可用期间这两个入口直接返回"服务暂不可用"，
宁可暂时拒绝新的验证与登录，也不在失去计数能力时放行。
"""
from __future__ import annotations

from rest_framework.throttling import BaseThrottle

from . import cache
from .cache import Keys, RedisUnavailable
from .exceptions.errors import ACCOUNT_LOCKED, TOO_MANY_REQUESTS, VERIFY_THROTTLED, BizError, service_unavailable


class FailureThrottle:
    """失败计数与封禁：窗口期内失败达到上限后，在封禁期内一律拒绝；封禁期过后计数重新开始。"""

    def __init__(self, scope: str):
        self.scope = scope

    def _fail_key(self, ident: str) -> str:
        return Keys.THROTTLE_FAIL.format(scope=self.scope, ident=ident)

    def _lock_key(self, ident: str) -> str:
        return Keys.THROTTLE_LOCK.format(scope=self.scope, ident=ident)

    def is_locked(self, ident: str) -> bool:
        """是否处于封禁期内。Redis 不可用时按"服务暂不可用"处理，不猜。"""
        try:
            return cache.get(self._lock_key(ident), None, strict=True) is not None
        except RedisUnavailable as exc:
            raise service_unavailable("限流计数不可用") from exc

    def fail(self, ident: str, *, limit: int, window_seconds: int, lock_seconds: int) -> bool:
        """记一次失败；达到上限时开始封禁并返回 True。"""
        try:
            count = cache.incr(self._fail_key(ident), window_seconds)
            if count >= limit:
                cache.set(self._lock_key(ident), 1, lock_seconds, strict=True)
                cache.delete(self._fail_key(ident), strict=True)
                return True
        except RedisUnavailable as exc:
            raise service_unavailable("限流计数不可用") from exc
        return False

    def reset(self, ident: str) -> None:
        """成功之后清零失败计数（只清计数，不清封禁）。"""
        cache.delete(self._fail_key(ident))


# 按来源 IP 的验证频率（验证前不知道用户输入的是哪个授权码，所以按 IP 而不是按授权码计数）
verify_throttle = FailureThrottle("verify")
# 后台登录按账号与 IP 两个维度计数
login_account_throttle = FailureThrottle("login-account")
login_ip_throttle = FailureThrottle("login-ip")


def ensure_not_locked(throttle: FailureThrottle, ident: str, error: BizError) -> None:
    if throttle.is_locked(ident):
        raise error


def raise_if_verify_locked(ip: str) -> None:
    ensure_not_locked(verify_throttle, ip, BizError(VERIFY_THROTTLED))


def raise_if_login_locked(username: str, ip: str) -> None:
    ensure_not_locked(login_account_throttle, username.lower(), BizError(ACCOUNT_LOCKED))
    ensure_not_locked(login_ip_throttle, ip, BizError(ACCOUNT_LOCKED))


def parse_rate(rate: str) -> tuple[int, int] | None:
    """'30/min' → (30, 60)；空值表示不限。"""
    if not rate:
        return None
    try:
        amount, period = rate.split("/")
        seconds = {"s": 1, "m": 60, "h": 3600, "d": 86400}[period[0].lower()]
        return int(amount), seconds
    except (ValueError, KeyError, IndexError):
        return None


class RedisRateThrottle(BaseThrottle):
    """DRF 限流类：按客户端 IP 计数，key = uamp:throttle:rate:{scope}:{ip}。Redis 故障时放行。"""

    scope = "default"
    rate = "120/min"

    def allow_request(self, request, view):
        from .utils.client import get_client_ip

        parsed = parse_rate(self.rate)
        if not parsed:
            return True
        amount, seconds = parsed
        key = Keys.THROTTLE_RATE.format(scope=self.scope, ident=get_client_ip(request))
        try:
            count = cache.incr(key, seconds)
        except RedisUnavailable:
            return True
        if count > amount:
            raise BizError(TOO_MANY_REQUESTS, status=429)
        return True

    def wait(self):  # pragma: no cover - DRF 仅在响应头里用到
        return None


class LoginRateThrottle(RedisRateThrottle):
    scope = "login"
    rate = "30/min"


class VerifyRateThrottle(RedisRateThrottle):
    scope = "verify"
    rate = "30/min"
