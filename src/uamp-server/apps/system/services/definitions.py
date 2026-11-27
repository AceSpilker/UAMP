"""系统参数目录：平台的全部可在线调整参数，固定常量。

部署相关与敏感项走环境变量（settings），不在这里；系统参数在后台修改后立即生效（缓存主动失效）。
读取统一走 system.services.get_config(key)。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

DEFAULT_RESERVED_PATHS = [
    "/admin",
    "/portal",
    "/static",
    "/api",
    "/_uamp",
    "/healthz",
    "/readyz",
    "/favicon.ico",
    "/robots.txt",
]
DEFAULT_UPSTREAM_ALLOWLIST = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8"]

GROUPS: tuple[tuple[str, str], ...] = (
    ("platform", "平台信息"),
    ("session", "会话"),
    ("authcode", "授权码策略"),
    ("security", "登录与访问限制"),
    ("nginx", "Nginx"),
    ("log", "日志保留"),
    ("health", "健康检查"),
    ("app", "应用图标"),
    ("system", "系统信息"),
)
GROUP_LABELS = dict(GROUPS)

# json 数组元素的校验方式
ITEM_KINDS = ("cidr", "domain", "path", "string")


@dataclass(frozen=True)
class Param:
    key: str
    default: Any
    type: str  # string / int / bool / json
    group: str
    label: str
    description: str = ""
    minimum: int | None = None  # int 的取值范围
    maximum: int | None = None
    choices: tuple = ()  # string 的可选值
    pattern: str | None = None  # string 的正则
    kind: str | None = None  # url / origin：string 的额外校验；cidr / domain / path / string：json 数组元素
    readonly: bool = False  # 只读：后台只展示
    builtin: bool = True  # 内置：不可删除
    sort: int = 0
    base: list | None = field(default=None)  # json 数组必须包含的基础项（只能在此基础上增加）


def _params() -> list[Param]:
    return [
        # ---- 平台信息 ----
        Param("platform.name", "UAMP 统一应用管理平台", "string", "platform", "平台名称", "显示在门户与后台", sort=1),
        Param(
            "platform.name_en",
            "",
            "string",
            "platform",
            "平台英文名称",
            "英文界面使用；为空时英文界面也显示中文名称",
            sort=2,
        ),
        Param("platform.logo", "", "string", "platform", "平台 Logo 地址", "留空则只显示名称", kind="url", sort=3),
        Param(
            "platform.default_locale",
            "zh-CN",
            "string",
            "platform",
            "默认界面语言",
            "用户自己切换过的，以浏览器里记住的选择为准",
            choices=("zh-CN", "en-US"),
            sort=4,
        ),
        Param(
            "platform.icp_number",
            "辽ICP备2026003691号-2",
            "string",
            "platform",
            "ICP 备案号",
            "显示在门户与后台登录页底部的页脚；留空则不显示",
            sort=5,
        ),
        Param(
            "platform.icp_link",
            "https://beian.miit.gov.cn/",
            "string",
            "platform",
            "ICP 备案系统地址",
            "ICP 备案号指向的工信部备案系统",
            kind="url",
            sort=6,
        ),
        Param(
            "platform.police_record_number",
            "辽公网安备21021102002074号",
            "string",
            "platform",
            "公安备案号",
            "显示在页脚的 ICP 备案号后面；留空则不显示",
            sort=7,
        ),
        Param(
            "platform.police_record_url",
            "https://beian.mps.gov.cn/#/query/webSearch?code=21021102002074",
            "string",
            "platform",
            "公安备案查询地址",
            "公安备案号指向的公安备案系统查询地址",
            kind="url",
            sort=8,
        ),
        Param(
            "platform.domain",
            "https://uamp.example.com",
            "string",
            "platform",
            "平台域名",
            "用于 Origin 校验与跳转地址生成",
            kind="origin",
            sort=9,
        ),
        Param(
            "portal.default_page",
            "/portal",
            "string",
            "platform",
            "门户默认页面",
            "验证成功后的默认页面",
            pattern=r"^/[A-Za-z0-9_\-/]*$",
            sort=10,
        ),
        # ---- 会话 ----
        Param(
            "session.default_duration_minutes",
            10080,
            "int",
            "session",
            "默认会话时长（分钟）",
            "新建授权码时会话时长的默认值，即 7 天；只影响之后新建的授权码",
            minimum=1,
            sort=1,
        ),
        Param(
            "session.max_duration_minutes",
            525600,
            "int",
            "session",
            "最大会话时长（分钟）",
            "单个授权码的会话时长允许的最大值，默认 365 天；调小后已有的更长时长保持不变，再次编辑时必须改到范围内",
            minimum=1,
            sort=2,
        ),
        Param(
            "session.renew_enabled", True, "bool", "session", "自动续期", "关闭后会话在登录时间加会话时长到期", sort=3
        ),
        # ---- 授权码策略 ----
        Param(
            "authcode.prefix",
            "UAMP",
            "string",
            "authcode",
            "默认前缀",
            "生成授权码时使用的默认前缀，1–8 位大写字母与数字",
            pattern=r"^[A-Z0-9]{1,8}$",
            sort=1,
        ),
        Param(
            "authcode.custom_enabled",
            True,
            "bool",
            "authcode",
            "允许自定义授权码",
            "关闭后管理员只能使用系统生成的授权码",
            sort=2,
        ),
        Param(
            "authcode.verify_fail_limit",
            10,
            "int",
            "authcode",
            "验证失败次数上限",
            "按来源 IP 计数",
            minimum=1,
            maximum=1000,
            sort=3,
        ),
        Param(
            "authcode.verify_fail_window_minutes",
            5,
            "int",
            "authcode",
            "失败计数窗口（分钟）",
            "",
            minimum=1,
            maximum=1440,
            sort=4,
        ),
        Param(
            "authcode.verify_lock_minutes",
            15,
            "int",
            "authcode",
            "封禁时长（分钟）",
            "达到上限后拒绝该 IP 的时长",
            minimum=1,
            maximum=1440,
            sort=5,
        ),
        # ---- 登录与访问限制 ----
        Param(
            "security.admin_login_fail_limit",
            5,
            "int",
            "security",
            "后台登录失败次数上限",
            "按账号与 IP 两个维度计数",
            minimum=1,
            maximum=1000,
            sort=1,
        ),
        Param(
            "security.admin_login_lock_minutes",
            10,
            "int",
            "security",
            "后台账号锁定时长（分钟）",
            "",
            minimum=1,
            maximum=1440,
            sort=2,
        ),
        Param(
            "security.admin_ip_allowlist",
            [],
            "json",
            "security",
            "后台 IP 白名单",
            "JSON 数组，支持 CIDR；空 = 不限制",
            kind="cidr",
            sort=3,
        ),
        Param(
            "security.ip_blocklist",
            [],
            "json",
            "security",
            "IP 黑名单",
            "JSON 数组；命中的 IP 不能访问平台",
            kind="cidr",
            sort=4,
        ),
        # ---- Nginx ----
        Param(
            "nginx.upstream_allowlist",
            list(DEFAULT_UPSTREAM_ALLOWLIST),
            "json",
            "nginx",
            "代理目标允许网段",
            "JSON 数组。必须是 Agent 硬边界的子集，保存时校验",
            kind="cidr",
            sort=1,
        ),
        Param(
            "nginx.upstream_domain_allowlist",
            [],
            "json",
            "nginx",
            "允许的域名后缀",
            "JSON 数组，支持不带点的容器名。为空 = 不允许域名目标；必须是 Agent 硬边界的子集",
            kind="domain",
            sort=2,
        ),
        Param(
            "nginx.reserved_paths",
            list(DEFAULT_RESERVED_PATHS),
            "json",
            "nginx",
            "平台保留路径",
            "应用不可使用的访问路径（JSON 数组），可在默认基础上增加",
            kind="path",
            base=DEFAULT_RESERVED_PATHS,
            sort=3,
        ),
        # ---- 日志保留 ----
        Param(
            "log.access_retention_days",
            90,
            "int",
            "log",
            "访问日志保留天数",
            "到期打删除标记，不删行",
            minimum=7,
            maximum=3650,
            sort=1,
        ),
        Param(
            "log.operation_retention_days", 365, "int", "log", "操作日志保留天数", "", minimum=30, maximum=3650, sort=2
        ),
        Param(
            "log.usage_retention_days", 180, "int", "log", "授权使用记录保留天数", "", minimum=7, maximum=3650, sort=3
        ),
        Param(
            "log.session_retention_days",
            90,
            "int",
            "log",
            "已结束会话记录保留天数",
            "",
            minimum=7,
            maximum=3650,
            sort=4,
        ),
        # ---- 健康检查 ----
        Param(
            "health.check_interval_seconds",
            60,
            "int",
            "health",
            "检查间隔（秒）",
            "10–3600；下次调度起生效",
            minimum=10,
            maximum=3600,
            sort=1,
        ),
        Param("health.timeout_seconds", 5, "int", "health", "单次探测超时（秒）", "", minimum=1, maximum=60, sort=2),
        Param(
            "health.failure_threshold",
            2,
            "int",
            "health",
            "异常判定阈值",
            "连续失败多少次判定为异常",
            minimum=1,
            maximum=100,
            sort=3,
        ),
        Param(
            "health.record_retention_days", 7, "int", "health", "正常记录保留天数", "", minimum=1, maximum=3650, sort=4
        ),
        Param(
            "health.anomaly_retention_days",
            180,
            "int",
            "health",
            "异常记录保留天数",
            "",
            minimum=1,
            maximum=3650,
            sort=5,
        ),
        # ---- 应用图标 ----
        Param(
            "app.icon_probe_timeout_seconds",
            5,
            "int",
            "app",
            "图标探测超时（秒）",
            "单次图标探测的超时，范围 1–30",
            minimum=1,
            maximum=30,
            sort=1,
        ),
        Param(
            "app.icon_daily_probe_enabled",
            True,
            "bool",
            "app",
            "每天自动重新探测图标",
            "只针对探测得到的图标、并且应用打开了“图标变化时自动更新”；有变化才更新",
            sort=2,
        ),
        # ---- 系统信息 ----
        Param("system.version", "V1.1", "string", "system", "系统版本", "只读", readonly=True, sort=1),
    ]


PARAMS: tuple[Param, ...] = tuple(_params())
PARAM_BY_KEY: dict[str, Param] = {p.key: p for p in PARAMS}
DEFAULTS: dict[str, Any] = {p.key: p.default for p in PARAMS}
