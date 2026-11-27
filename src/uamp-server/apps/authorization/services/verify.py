"""授权码验证：授权用户进入平台的资格判定，通过后创建服务端会话。

判定顺序固定（业务流程文档）：IP 与频率 → 格式与存在 → 已禁用 → 待启用 → 未生效 → 已过期 → 使用次数 →
并发会话数 → 应用范围。所有检查与写入在一个数据库事务内完成，并对授权码行加锁，保证使用次数与并发会话数
在高并发验证下不被突破；失败记录在事务回滚之后补写。每次验证无论成败都写一条使用记录。
"""
from __future__ import annotations

from typing import TYPE_CHECKING

from django.db import transaction
from django.db.models import F

from apps.permission.services.access import online_session_count
from apps.permission.services.session import SessionStore
from apps.system.services import get_config
from common.exceptions.errors import CODE_NO_APPS, CODE_NOT_FOUND, CODE_SESSION_LIMIT, BizError
from common.throttling import raise_if_verify_locked, verify_throttle

from ..models import AuthCode
from .authz import authorized_app_ids, code_problem, problem_error
from .code import hash_code, is_wellformed, normalize
from .usage import usage_log_failure, usage_log_success

if TYPE_CHECKING:                                     # 只用于类型标注：authorization 的服务不在运行时引用会话模型
    from apps.permission.models import AuthSession


def verify(
    raw_code: str,
    ip: str,
    user_agent: str,
    *,
    exclude_session_id: int | None = None,
) -> tuple[AuthSession, str]:
    """验证授权码，返回 (会话记录, 会话令牌明文)。失败统一抛 BizError，并写一条使用记录。

    exclude_session_id：调用方浏览器里已有的那个会话（同一浏览器重新验证时传入）。统计并发会话数时把它排除，
    否则并发上限为 1 的授权码在同一个浏览器里无法重新验证。
    """
    raise_if_verify_locked(ip)                        # ① IP 验证频率（IP 黑名单由后台守卫中间件判定，排在最前面）
    code = normalize(raw_code or "")                  # 系统生成与自定义走同一条验证路径
    if not is_wellformed(code):
        raise usage_log_failure(None, ip, user_agent, reason=CODE_NOT_FOUND, raw=code)
    auth_code = AuthCode.objects.filter(code_hash=hash_code(code)).first()
    if auth_code is None:
        _count_failure(ip)
        raise usage_log_failure(None, ip, user_agent, reason=CODE_NOT_FOUND, raw=code)

    try:
        with transaction.atomic():
            locked = AuthCode.objects.select_for_update().filter(pk=auth_code.pk).first()
            if locked is None:                        # 查库与加锁之间被删除：视同不存在
                auth_code = None
                raise BizError(CODE_NOT_FOUND)
            auth_code = locked
            problem = code_problem(auth_code)         # 状态、有效期、使用次数
            if problem:
                raise problem_error(problem, auth_code)
            if auth_code.max_concurrent_sessions:
                online = online_session_count(auth_code.pk, exclude_id=exclude_session_id)
                if online >= auth_code.max_concurrent_sessions:
                    raise BizError(CODE_SESSION_LIMIT)
            if not authorized_app_ids(auth_code):     # 至少一个启用中的应用
                raise BizError(CODE_NO_APPS)
            # 使用次数在数据库端自增，避免读改写竞争；updated_at 保持为管理员最后一次编辑的时间
            AuthCode.objects.filter(pk=auth_code.pk).update(usage_count=F("usage_count") + 1)
            session, token = SessionStore.create(auth_code, ip, user_agent)
            usage_log_success(auth_code, session)     # 与使用次数、会话在同一个事务里落库
    except BizError as exc:
        # 事务已回滚（使用次数、会话都没有写入），在这里补一条失败记录
        raise usage_log_failure(auth_code, ip, user_agent, reason=exc) from exc

    verify_throttle.reset(ip)
    return session.row, token


def _count_failure(ip: str) -> None:
    """记一次验证失败；阈值取系统参数（按来源 IP 计数：验证前不知道用户输入的是哪个授权码）。"""
    verify_throttle.fail(
        ip,
        limit=int(get_config("authcode.verify_fail_limit", 10)),
        window_seconds=int(get_config("authcode.verify_fail_window_minutes", 5)) * 60,
        lock_seconds=int(get_config("authcode.verify_lock_minutes", 15)) * 60,
    )


__all__ = ["verify"]
