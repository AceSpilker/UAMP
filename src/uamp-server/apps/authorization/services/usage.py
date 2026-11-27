"""授权使用记录：每次验证（无论成败）写一条，只增不改。

- 成功记录关联到验证时创建的会话，可据此查到会话的创建与结束时间；
- 失败记录带失败原因（验证判定顺序中对应的业务错误码）；
- 验证的授权码不存在时 code 为空，只保留用户输入规范化后的前 5 位作为掩码，完整输入不落库、不写日志。
"""
from __future__ import annotations

from typing import NoReturn

from common.exceptions.errors import BizError
from common.utils.client import parse_device
from common.utils.masking import mask_input_prefix

from ..models import AuthCode, AuthCodeUsage

RESULT_SUCCESS = "success"
RESULT_FAILED = "failed"


def record_usage(
    *,
    code: AuthCode | None,
    code_hint: str,
    result: str,
    reason: int | None = None,
    ip: str,
    user_agent: str,
    session_id: int | None = None,
) -> AuthCodeUsage:
    """写一条使用记录。reason 是失败时的业务错误码（库里按文本保存）；成功记录带上会话 id。"""
    return AuthCodeUsage.objects.create(
        code=code,
        code_hint=(code_hint or "?")[:8],
        result=result,
        reason=None if reason is None else str(reason)[:32],
        ip=(ip or "")[:64],
        user_agent=(user_agent or "")[:512],
        device=parse_device(user_agent)[:128],
        session_id=session_id,
    )


def usage_log_success(code: AuthCode, session) -> AuthCodeUsage:
    """验证成功：记录关联到刚创建的会话。"""
    return record_usage(
        code=code,
        code_hint=code.code_hint,
        result=RESULT_SUCCESS,
        ip=session.row.ip,
        user_agent=session.row.user_agent,
        session_id=session.id,
    )


def usage_log_failure(
    code: AuthCode | None,
    ip: str,
    user_agent: str,
    reason: BizError | int,
    raw: str = "",
) -> NoReturn:
    """写一条失败记录，然后抛出对应的 BizError。

    授权码不存在（code 为 None）时只保留规范化输入的前 5 位作为掩码；raw 必须是规范化之后的输入。
    """
    error = reason if isinstance(reason, BizError) else BizError(reason)
    hint = code.code_hint if code is not None else mask_input_prefix(raw)
    record_usage(code=code, code_hint=hint, result=RESULT_FAILED, reason=error.code, ip=ip, user_agent=user_agent)
    raise error


__all__ = ["RESULT_FAILED", "RESULT_SUCCESS", "record_usage", "usage_log_failure", "usage_log_success"]
