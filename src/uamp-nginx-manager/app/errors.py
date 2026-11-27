"""错误码、HTTP 状态与异常类型。

Agent 对外只使用这里登记的错误码，main.py 把它们统一转成
    {"ok": false, "error": {"code", "message", "detail"}}
code 供 Django 机器读取，message 与 detail 供管理员阅读（例如 nginx -t 输出中带文件与行号的 emerg 行）。
没有登记的异常一律按 INTERNAL_ERROR 处理，堆栈只进容器日志，不回给调用方。
"""

from __future__ import annotations

from typing import Any

STATUS: dict[str, int] = {
    "UNAUTHORIZED": 401,
    "REPLAYED": 401,
    "LOCKED": 409,
    "CONTENT_TOO_LARGE": 413,
    "BAD_REQUEST": 422,
    "FORBIDDEN_DIRECTIVE": 422,
    "TARGET_NOT_ALLOWED": 422,
    "VALIDATION_FAILED": 422,
    "NOT_FOUND": 404,
    "METHOD_NOT_ALLOWED": 405,
    "NGINX_NOT_RUNNING": 503,
    "INSTALL_MISMATCH": 500,
    "PUBLISH_FAILED_ROLLED_BACK": 500,
    "PUBLISH_FAILED_ROLLBACK_FAILED": 500,
    "INTERNAL_ERROR": 500,
}

MESSAGE: dict[str, str] = {
    "UNAUTHORIZED": "令牌或签名无效",
    "REPLAYED": "请求被重放",
    "LOCKED": "已有发布或回滚在执行",
    "CONTENT_TOO_LARGE": "内容超过大小上限",
    "BAD_REQUEST": "请求不合法",
    "FORBIDDEN_DIRECTIVE": "内容未通过白名单",
    "TARGET_NOT_ALLOWED": "目标地址不在允许范围",
    "VALIDATION_FAILED": "nginx -t 未通过",
    "NOT_FOUND": "接口不存在",
    "METHOD_NOT_ALLOWED": "方法不允许",
    "NGINX_NOT_RUNNING": "找不到 master 进程",
    "PUBLISH_FAILED_ROLLED_BACK": "发布失败，已自动回滚",
    "PUBLISH_FAILED_ROLLBACK_FAILED": "回滚也失败，需要人工介入",
    "INTERNAL_ERROR": "Agent 内部错误",
}

# 只在 Agent 内部出现的原因码 → 对外的错误码。替换后回读哈希不一致时同样立即恢复了上一版本，
# 对 Django 而言就是一次"发布失败，已回滚"，不必再为它单独定义处理方式。
WIRE_CODE: dict[str, str] = {"INSTALL_MISMATCH": "PUBLISH_FAILED_ROLLED_BACK"}


class AgentError(Exception):
    """带机器可读错误码的异常；status 是它对应的 HTTP 状态。"""

    def __init__(self, code: str, detail: str = "", *, message: str | None = None) -> None:
        self.code = code
        self.detail = detail
        self.wire_code = WIRE_CODE.get(code, code)
        self.message = message or MESSAGE.get(self.wire_code, code)
        self.status = STATUS[self.wire_code]
        super().__init__(f"{self.wire_code}: {self.message}" + (f"（{detail}）" if detail else ""))

    def to_dict(self) -> dict[str, Any]:
        return {"code": self.wire_code, "message": self.message, "detail": self.detail}


class AuthError(AgentError):
    """令牌或签名无效（UNAUTHORIZED），或者请求被重放（REPLAYED）。"""


class ContentTooLargeError(AgentError):
    def __init__(self, detail: str = "") -> None:
        super().__init__("CONTENT_TOO_LARGE", detail)


class LockedError(AgentError):
    def __init__(self, detail: str = "") -> None:
        super().__init__("LOCKED", detail)


class BadRequest(AgentError):
    """请求体或参数不符合接口约定，例如带了 path、cmd 这类多余字段。"""

    def __init__(self, detail: str = "") -> None:
        super().__init__("BAD_REQUEST", detail)


class ContentError(AgentError):
    """内容未通过白名单：FORBIDDEN_DIRECTIVE（指令、写法、结构）或 TARGET_NOT_ALLOWED（目标地址）。"""


class ValidationError(AgentError):
    """暂存校验时 nginx -t 未通过，detail 是输出中的 emerg 行。"""

    def __init__(self, detail: str = "") -> None:
        super().__init__("VALIDATION_FAILED", detail)


class NginxError(AgentError):
    def __init__(self, detail: str = "") -> None:
        super().__init__("NGINX_NOT_RUNNING", detail)


class PublishError(AgentError):
    """发布、回滚、重载的失败：由 publisher 负责写审计（带着是否回滚与分步结果），main.py 不再重复记录。"""
