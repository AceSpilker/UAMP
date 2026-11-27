"""业务错误：BizError 与错误码常量。提示文案集中在这里，同一个错误在不同接口不会出现不同说法。

业务代码需要报错时只抛 BizError(错误码)，视图里不写 try/except：
    raise BizError(30004) from None
    raise BizError(30006, detail="不允许的指令: include") from None
    raise BizError(10001, errors=[("rule.access_path", "访问路径格式非法")]) from None
"""
from __future__ import annotations

# ---- 通用 ----
OK = 0
PARAM_INVALID = 10001            # 参数错误（data.errors 为字段级错误）
NOT_FOUND = 10002                # 资源不存在
DATA_CONFLICT = 10003            # 数据冲突
TOO_MANY_REQUESTS = 10004        # 请求过于频繁
SERVER_ERROR = 10005             # 服务器内部错误（data.trace_id）
FORBIDDEN = 10006                # 无操作权限（权限点不足）
SERVICE_UNAVAILABLE = 10005      # 依赖的外部实例不可用：与 SERVER_ERROR 同码，HTTP 503

# ---- 授权验证 ----
CODE_NOT_FOUND = 20001           # 授权码不存在或输入有误（格式错误与不存在共用）
CODE_DISABLED = 20002            # 授权码已被禁用
CODE_EXPIRED = 20003             # 授权码已过期
CODE_NOT_STARTED = 20004         # 授权码尚未生效
CODE_PENDING = 20005             # 授权码尚未启用（待启用）
CODE_USAGE_EXHAUSTED = 20006     # 使用次数已达上限
CODE_SESSION_LIMIT = 20007       # 在线会话数已达上限
CODE_NO_APPS = 20008             # 未分配可访问应用
VERIFY_THROTTLED = 20009         # 验证失败次数过多（按来源 IP）
IP_BLOCKED = 20010               # 当前 IP 不允许访问
SESSION_INVALID = 20011          # 会话未登录或已失效
APP_FORBIDDEN = 20012            # 无权访问该应用
APP_DISABLED = 20013             # 应用已停用
CUSTOM_CODE_INVALID = 20014      # 自定义授权码不符合要求
CODE_TAKEN = 20015               # 授权码已被使用
CUSTOM_CODE_DISABLED = 20016     # 未开放自定义授权码

# ---- 应用与代理 ----
APP_CODE_EXISTS = 30001          # 应用编码已存在
PATH_INVALID = 30002             # 访问路径格式非法
PATH_CONFLICT = 30003            # 访问路径与已有规则冲突
PATH_RESERVED = 30004            # 访问路径为平台保留路径
TARGET_NOT_ALLOWED = 30005       # 目标地址不在允许范围
CONFIG_UNSAFE = 30006            # 配置内容未通过安全校验
NGINX_SYNTAX = 30007             # Nginx 配置语法校验失败
PUBLISH_BUSY = 30008             # 已有发布任务进行中
RULES_CHANGED = 30009            # 规则已变更，请重新预览
AGENT_UNAVAILABLE = 30010        # Agent 不可用
PUBLISH_FAILED_ROLLED_BACK = 30011   # 配置发布失败，已回滚
ROLLBACK_FAILED = 30012          # 配置回滚失败，需人工处理

# ---- 后台认证 ----
BAD_CREDENTIALS = 40001          # 用户名或密码错误
ACCOUNT_LOCKED = 40002           # 账号已锁定
ACCOUNT_DISABLED = 40003         # 账号已禁用
ADMIN_UNAUTHENTICATED = 40004    # 管理员未登录或会话过期
BAD_OLD_PASSWORD = 40005         # 原密码错误
ADMIN_IP_DENIED = 40006          # 当前 IP 无权访问管理后台
CSRF_FAILED = 40007              # CSRF 校验失败

# 错误码 → (提示文案, HTTP 状态码)
ERRORS: dict[int, tuple[str, int]] = {
    OK: ("ok", 200),
    PARAM_INVALID: ("参数错误", 400),
    NOT_FOUND: ("资源不存在", 404),
    DATA_CONFLICT: ("数据冲突", 409),
    TOO_MANY_REQUESTS: ("请求过于频繁", 429),
    SERVER_ERROR: ("服务器内部错误", 500),
    FORBIDDEN: ("无操作权限", 403),
    CODE_NOT_FOUND: ("授权码不存在或输入有误", 401),
    CODE_DISABLED: ("授权码已被禁用，请联系管理员", 403),
    CODE_EXPIRED: ("授权码已过期，请联系管理员", 403),
    CODE_NOT_STARTED: ("授权码尚未生效", 403),
    CODE_PENDING: ("授权码尚未启用", 403),
    CODE_USAGE_EXHAUSTED: ("授权码使用次数已达上限", 403),
    CODE_SESSION_LIMIT: ("在线会话数已达上限，请先退出其他会话", 403),
    CODE_NO_APPS: ("授权码未分配可访问应用", 403),
    VERIFY_THROTTLED: ("验证失败次数过多", 429),
    IP_BLOCKED: ("当前 IP 不允许访问", 403),
    SESSION_INVALID: ("会话未登录或已失效", 401),
    APP_FORBIDDEN: ("无权访问该应用", 403),
    APP_DISABLED: ("应用已停用", 403),
    CUSTOM_CODE_INVALID: ("自定义授权码不符合要求", 422),
    CODE_TAKEN: ("授权码已被使用", 409),
    CUSTOM_CODE_DISABLED: ("未开放自定义授权码", 403),
    APP_CODE_EXISTS: ("应用编码已存在", 409),
    PATH_INVALID: ("访问路径格式非法", 422),
    PATH_CONFLICT: ("访问路径与已有规则冲突", 409),
    PATH_RESERVED: ("访问路径为平台保留路径", 422),
    TARGET_NOT_ALLOWED: ("目标地址不在允许范围", 422),
    CONFIG_UNSAFE: ("配置内容未通过安全校验", 422),
    NGINX_SYNTAX: ("Nginx 配置语法校验失败", 422),
    PUBLISH_BUSY: ("已有发布任务进行中", 409),
    RULES_CHANGED: ("规则已变更，请重新预览", 409),
    AGENT_UNAVAILABLE: ("Agent 不可用", 503),
    PUBLISH_FAILED_ROLLED_BACK: ("配置发布失败，已回滚", 502),
    ROLLBACK_FAILED: ("配置回滚失败，需人工处理", 502),
    BAD_CREDENTIALS: ("用户名或密码错误", 401),
    ACCOUNT_LOCKED: ("账号已锁定", 403),
    ACCOUNT_DISABLED: ("账号已禁用", 403),
    ADMIN_UNAUTHENTICATED: ("管理员未登录或会话过期", 401),
    BAD_OLD_PASSWORD: ("原密码错误", 422),
    ADMIN_IP_DENIED: ("当前 IP 无权访问管理后台", 403),
    CSRF_FAILED: ("CSRF 校验失败", 403),
}

SERVICE_UNAVAILABLE_MESSAGE = "服务暂不可用，请稍后重试"


class BizError(Exception):
    """携带业务错误码的异常，由全局异常处理器收敛为统一响应体。"""

    def __init__(
        self,
        code: int,
        *,
        message: str | None = None,
        data: dict | None = None,
        status: int | None = None,
        detail: str | None = None,
        errors: list | None = None,
    ):
        self.code = int(code)
        default_message, default_status = ERRORS.get(self.code, ("服务器内部错误", 500))
        self.message = message or default_message
        self.http_status = int(status or default_status)
        self.data = dict(data) if data else None
        if errors:
            # 参数错误的字段级明细：[{field, message}]，嵌套字段用点号（rule.access_path）
            self.data = {"errors": [{"field": str(field), "message": str(msg)} for field, msg in errors]}
        elif detail is not None:
            self.data = {"detail": detail}
        super().__init__(f"[{self.code}] {self.message}")


def param_error(field: str, message: str) -> BizError:
    return BizError(PARAM_INVALID, errors=[(field, message)])


def service_unavailable(detail: str = "依赖的外部实例暂不可用") -> BizError:
    """Redis 等外部实例不可用：验证与登录在失去计数能力时宁可暂时拒绝。"""
    return BizError(SERVER_ERROR, message=SERVICE_UNAVAILABLE_MESSAGE, status=503, detail=detail)
