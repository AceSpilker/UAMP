"""管理员认证：登录、登出、修改密码。

登录依次检查（设计文档"管理员认证与角色权限"）：
  来源 IP 是否在后台白名单 / 黑名单（后台守卫中间件）→ 账号是否被锁定 → 账号是否启用 → 密码是否正确。
失败按"账号"与"IP"两个维度在 Redis 累计计数，默认 5 分钟内 5 次失败锁定 10 分钟；成功后清零。
登录成功、登录失败、登出发生在管理员身份确立之前，操作日志由这里直接写入（不走操作日志中间件）。

后台会话沿用 Django 自带的认证与服务端会话（会话后端见 common/sessions.py），这里只负责
建立会话并绑定会话纪元：纪元一变，该管理员的其他会话在下一次请求即被视为未登录。
"""
from __future__ import annotations

import math
from typing import NoReturn

from django.contrib.auth import login as django_login
from django.contrib.auth import logout as django_logout
from django.contrib.auth import update_session_auth_hash
from django.http import HttpRequest
from django.utils import timezone
from rest_framework.request import Request

from apps.system.services import get_config
from common.authentication import bind_epoch, new_epoch
from common.cache import Keys, RedisUnavailable
from common.cache import get as cache_get
from common.cache import ttl as cache_ttl
from common.exceptions.errors import (
    ACCOUNT_DISABLED,
    ACCOUNT_LOCKED,
    BAD_CREDENTIALS,
    BAD_OLD_PASSWORD,
    BizError,
    param_error,
    service_unavailable,
)
from common.throttling import login_account_throttle, login_ip_throttle, raise_if_login_locked
from common.utils.client import get_client_ip

from ..models import Admin
from .accounts import password_problems
from .permissions import profile_data

LOG_MODULE = "system"                   # 管理员与角色属于"系统管理"
LOGIN_WINDOW_SECONDS = 5 * 60           # 登录失败计数的窗口：固定 5 分钟
TARGET_TYPE = "admin"


# ------------------------------------------------------------------ 小工具
def http_request(request: Request | HttpRequest) -> HttpRequest:
    """登录、登出、改密要操作 Django 的会话与 request.user，统一用原始的 HttpRequest。"""
    return getattr(request, "_request", request)


def write_auth_log(request: HttpRequest | None, **fields) -> None:
    """写一条管理员认证相关的操作日志（监控日志组提供 write_operation_log，它自己保证不向调用方抛异常）。"""
    from apps.audit.services import write_operation_log  # 延迟导入：不在模块顶层依赖别的组

    write_operation_log(request=request, module=LOG_MODULE, **fields)


def _rotate_epoch(admin_id: int) -> str:
    """换一个会话纪元。Redis 不可用时明确报错：不悄悄留下"密码改了但旧会话还有效"的状态。"""
    try:
        return new_epoch(int(admin_id))
    except RedisUnavailable as exc:
        raise service_unavailable("会话纪元不可用") from exc


# ------------------------------------------------------------------ 登录
def _remaining_attempts(account: str, limit: int) -> int | None:
    """失败记账后账号维度还剩几次尝试（登录页提示"剩余尝试次数 N"用）。

    读的是 fail() 刚写回的计数新值；键不在（计数刚被清或封禁后已删）返回 None，调用方就不返回次数，不猜。
    detail 里只有次数，不含账号与来源信息。
    """
    count = cache_get(Keys.THROTTLE_FAIL.format(scope=login_account_throttle.scope, ident=account))
    return None if count is None else max(limit - int(count), 0)


def _lock_remaining_minutes(account: str, ip: str) -> int:
    """锁定剩余时间（分钟，向上取整）：账号与 IP 两个维度取较大的剩余 TTL；读不到 TTL 时按配置的锁定时长。"""
    seconds = max(
        cache_ttl(Keys.THROTTLE_LOCK.format(scope=scope, ident=ident))
        for scope, ident in ((login_account_throttle.scope, account or "-"), (login_ip_throttle.scope, ip))
    )
    if seconds <= 0:
        seconds = int(get_config("security.admin_login_lock_minutes", 10)) * 60
    return max(1, math.ceil(seconds / 60))


def _fail_login(request: HttpRequest, entered: str, account: str, ip: str, admin: Admin | None) -> NoReturn:
    """用户名或密码错误：写一条失败日志（含输入的用户名与来源 IP，不含密码），两个维度各记一次失败。

    还有剩余次数时 data 里带"剩余尝试次数 N"（UI 原型的登录页承诺）；本次失败正好触发封禁时不带（剩余 0，
    下一次尝试直接返回 40002 与锁定剩余时间）。
    """
    error = BizError(BAD_CREDENTIALS)
    write_auth_log(
        request,
        admin_id=admin.pk if admin is not None else None,
        username=entered[:64],
        action="admin.login",
        target_type=TARGET_TYPE if admin is not None else None,
        target_id=admin.pk if admin is not None else None,
        description="登录失败：用户名或密码错误",
        result="failed",
        status_code=error.http_status,
        error_message=error.message,
    )
    limit = int(get_config("security.admin_login_fail_limit", 5))
    lock_seconds = int(get_config("security.admin_login_lock_minutes", 10)) * 60
    window_seconds = LOGIN_WINDOW_SECONDS
    account_locked = login_account_throttle.fail(account or "-", limit=limit, window_seconds=window_seconds,
                                                 lock_seconds=lock_seconds)
    login_ip_throttle.fail(ip, limit=limit, window_seconds=window_seconds, lock_seconds=lock_seconds)
    remaining = 0 if account_locked else _remaining_attempts(account or "-", limit)
    if remaining:
        error = BizError(BAD_CREDENTIALS, detail=f"剩余尝试次数 {remaining}")
    raise error


def login(request: Request, username: str, password: str) -> Admin:
    """登录成功返回管理员并建立后台会话；失败抛 BizError（40001 / 40002 / 40003）。

    40001 在 data.detail 带剩余尝试次数（还有剩余时）、40002 在 data.detail 带锁定剩余约几分钟，
    供登录页提示；detail 只有次数与时间，不回显其他账号信息。
    """
    request = http_request(request)
    ip = get_client_ip(request)
    entered = (username or "").strip()
    account = entered.lower()

    # ① 账号与 IP 两个维度是否处于锁定期（Redis 不可用时间接返回"服务暂不可用"，不放行）
    try:
        raise_if_login_locked(account, ip)
    except BizError as exc:
        # 锁定期（40002）在 data.detail 带"锁定剩余约 X 分钟"（UI 原型的登录页承诺）；其他错误（Redis 不可用等）原样抛出
        if exc.code == ACCOUNT_LOCKED:
            exc.data = {"detail": f"锁定剩余约 {_lock_remaining_minutes(account, ip)} 分钟"}
        write_auth_log(
            request,
            username=entered[:64],
            action="admin.login",
            description="登录被拒绝：账号已锁定",
            result="failed",
            status_code=exc.http_status,
            error_message=exc.message,
        )
        raise

    # ② 账号存在且启用（用户名不区分大小写：库里一律保存为小写）
    admin = Admin.objects.filter(username=account).first() if account else None
    if admin is not None and not admin.is_active:
        error = BizError(ACCOUNT_DISABLED)
        write_auth_log(
            request,
            admin_id=admin.pk,
            username=entered[:64],
            action="admin.login",
            target_type=TARGET_TYPE,
            target_id=admin.pk,
            description="登录被拒绝：账号已禁用",
            result="failed",
            status_code=error.http_status,
            error_message=error.message,
        )
        raise error

    # ③ 密码。账号不存在时也算一次密码哈希：不用响应时间区分"账号不存在"与"密码错误"
    if admin is None:
        Admin().set_password(password or "")
        _fail_login(request, entered, account, ip, None)
    if not admin.check_password(password or ""):
        _fail_login(request, entered, account, ip, admin)

    django_login(request, admin)                       # 建立后台会话（轮换会话键与 CSRF 令牌）
    bind_epoch(request, admin.pk)                      # 会话记住当前的会话纪元
    current = timezone.now()
    Admin.objects.filter(pk=admin.pk).update(last_login_at=current, last_login_ip=ip[:64], updated_at=current)
    admin.last_login_at, admin.last_login_ip = current, ip[:64]

    login_account_throttle.reset(account)              # 成功后两个维度的失败计数都清零
    login_ip_throttle.reset(ip)
    write_auth_log(
        request,
        admin_id=admin.pk,
        username=admin.username,
        action="admin.login",
        target_type=TARGET_TYPE,
        target_id=admin.pk,
        description="登录成功",
        result="success",
        status_code=200,
    )
    return admin


def profile(admin: Admin) -> dict:
    """管理员信息 + 权限点 + 菜单（AdminProfile）。"""
    return profile_data(admin)


# ------------------------------------------------------------------ 登出
def logout(request: Request) -> None:
    """登出：会话立即失效，并记一条操作日志。"""
    request = http_request(request)
    admin = getattr(request, "user", None)
    admin_id = admin.pk if admin is not None and getattr(admin, "is_authenticated", False) else None
    django_logout(request)
    write_auth_log(
        request,
        admin_id=admin_id,
        username=getattr(admin, "username", "") or "",
        action="admin.logout",
        target_type=TARGET_TYPE if admin_id is not None else None,
        target_id=admin_id,
        description="登出",
        result="success",
        status_code=200,
    )


# ------------------------------------------------------------------ 改密
def change_password(admin: Admin, old_password: str, new_password: str, *, request: Request | None = None) -> None:
    """修改密码：原密码必须正确，新密码须符合密码规则且不能与原密码相同。该管理员的其他会话立即失效。

    传入 request 时（管理员自己在后台改密）当前会话轮换会话键并重新绑定纪元，改完仍然保持登录；
    不传 request 时（别的模块调用）该管理员的全部会话失效。
    """
    if not admin.check_password(old_password or ""):
        raise BizError(BAD_OLD_PASSWORD)
    problems = ["新密码不能与原密码相同"] if new_password == old_password else password_problems(new_password, admin)
    if problems:
        raise param_error("new_password", problems[0])

    raw_request = http_request(request) if request is not None else None
    # 先换纪元：后面的步骤失败时密码还没改，直接重试即可，不会留下仍然有效的旧会话
    _rotate_epoch(admin.pk)
    admin.set_password(new_password)
    admin.save(update_fields=["password"])
    if raw_request is not None:
        # Django 在会话里记了密码的指纹，不更新它下一次请求会被当成未登录；这里顺带轮换会话键
        update_session_auth_hash(raw_request, admin)
        bind_epoch(raw_request, admin.pk)                  # 当前会话重新绑定到新纪元


__all__ = ["change_password", "login", "logout", "profile"]
