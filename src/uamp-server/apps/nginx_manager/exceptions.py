"""Agent 调用的异常。

业务代码对外只抛 BizError。AgentError 是服务层内部的中间形态：保留 Agent 的错误码、说明、明细与 HTTP 状态，
由 agent_client.translate() 翻译成平台错误码；发布 / 回滚还要据此写发布记录。
"""

from __future__ import annotations

# Agent 用 422 报出的四类错误：内容没有通过它的校验，线上文件没有被改动
CONTENT_ERROR_CODES = frozenset({"VALIDATION_FAILED", "FORBIDDEN_DIRECTIVE", "TARGET_NOT_ALLOWED", "CONTENT_TOO_LARGE"})
ROLLED_BACK = "PUBLISH_FAILED_ROLLED_BACK"
ROLLBACK_FAILED = "PUBLISH_FAILED_ROLLBACK_FAILED"


class AgentError(Exception):
    """Agent 返回了业务错误（ok = false）。"""

    def __init__(
        self,
        code: str = "INTERNAL_ERROR",
        message: str = "",
        detail: str | None = None,
        status: int = 502,
        steps: list | None = None,
    ):
        self.code = str(code or "INTERNAL_ERROR")
        self.message = str(message or "")
        self.detail = str(detail) if detail not in (None, "") else self.message
        self.status = int(status)
        self.steps = list(steps) if isinstance(steps, list) else None
        super().__init__(f"[{self.code}] {self.detail or self.message}")

    @property
    def is_content_error(self) -> bool:
        """内容在 Agent 侧没有通过校验：请求根本没走到替换文件那一步。"""
        return self.code in CONTENT_ERROR_CODES

    @classmethod
    def from_response(cls, payload: object, status: int) -> AgentError:
        """从 Agent 的失败响应 {"ok": false, "error": {code, message, detail, steps?}} 构造。"""
        error = payload.get("error") if isinstance(payload, dict) else None
        error = error if isinstance(error, dict) else {}
        return cls(
            code=str(error.get("code") or "INTERNAL_ERROR"),
            message=str(error.get("message") or ""),
            detail=error.get("detail"),
            status=status,
            steps=error.get("steps"),
        )


__all__ = ["CONTENT_ERROR_CODES", "ROLLBACK_FAILED", "ROLLED_BACK", "AgentError"]
