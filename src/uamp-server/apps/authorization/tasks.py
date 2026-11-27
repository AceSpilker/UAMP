"""定时任务：authorization.expire_sessions（beat 每分钟派发一次）。

- 把已过期的 active 会话落库为 expired（Redis 键到期即失效，这里只负责把记录补齐）；
- 核对还有在线会话的授权码：已删除、已禁用、已过期的，其在线会话置为 revoked。
  管理操作当时就会结束会话，这里是兜底，消息丢了下一次也会补上，重复执行是幂等的。

只做分批 UPDATE，不做物理删除。
"""
from __future__ import annotations

import logging

from celery import shared_task

from apps.permission.services.access import active_session_code_ids, expire_due_sessions, revoke_code_sessions
from apps.permission.services.session import REASON_CODE_DELETED, REASON_CODE_DISABLED, REASON_CODE_EXPIRED
from common.utils.time import now

from .models import STATUS_DISABLED, AuthCode

logger = logging.getLogger("uamp.auth")


@shared_task(name="authorization.expire_sessions")
def expire_sessions() -> dict:
    """把已过期的会话置为 expired，并结束已失效授权码的在线会话。返回 {expired, revoked}。"""
    current = now()
    expired = expire_due_sessions()

    code_ids = active_session_code_ids()
    codes = {code.pk: code for code in AuthCode.all_objects.filter(pk__in=code_ids)} if code_ids else {}
    revoked = 0
    for code_id in code_ids:
        code = codes.get(code_id)
        reason = None
        if code is None or code.is_deleted:
            reason = REASON_CODE_DELETED
        elif code.status == STATUS_DISABLED:
            reason = REASON_CODE_DISABLED
        elif code.expire_at is not None and code.expire_at <= current:
            reason = REASON_CODE_EXPIRED
        if reason:
            revoked += revoke_code_sessions(code_id, reason)

    if expired or revoked:
        logger.info("会话过期清理完成: expired=%s revoked=%s", expired, revoked)
    return {"expired": expired, "revoked": revoked}
