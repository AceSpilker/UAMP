#!/usr/bin/env python3
"""部署自检：在 web 容器里执行，逐项输出 ✔ / ✘，任何一项不通过就以退出码 1 结束。

    docker compose exec -T web python scripts/check_deploy.py

检查项（部署文档"部署自检与验收"）：环境变量齐全且三项密钥互不相同；DEBUG=False；数据库与 Redis 可连接；
迁移已全部执行、初始数据存在；Agent socket 可连接；片段文件存在；平台域名能通过 ALLOWED_HOSTS 校验；
容器时区是北京时间、数据库连接的会话时区是 +08:00；PLATFORM_ORIGIN 以 https:// 开头；运行账号的权限里
没有 DELETE、DROP、CREATE；web、worker、beat 的环境里没有发布账号的凭据。

- 用运行账号连接数据库（本脚本运行在 web 容器里，本来就没有发布账号的凭据）；
- 只从 apps 里导入不需要数据库的东西：Nginx 管理模块在函数里延迟导入，Agent 不可达不影响其他检查项；
- 输出里只说明密钥"有没有设置、是否相同"，绝不输出任何密钥或密码的取值。
"""
from __future__ import annotations

import itertools
import os
import re
import socket
import stat
import sys
import threading
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

BASE_DIR = Path(__file__).resolve().parent.parent
if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))

OK_MARK, FAIL_MARK = "✔", "✘"
AGENT_TIMEOUT = 3.0                     # 等 Agent 响应的秒数
MAX_REASON = 300                        # 一条原因最多显示的字符数

# 发布配置要求必填的环境变量（config/settings/prod.py），外加部署编排里的平台项
REQUIRED_ENV = (
    "SECRET_KEY", "AUTH_CODE_PEPPER", "AGENT_TOKEN", "MYSQL_PASSWORD", "MYSQL_HOST", "MYSQL_DATABASE", "MYSQL_USER",
    "REDIS_URL", "ALLOWED_HOSTS", "CSRF_TRUSTED_ORIGINS", "TZ",
)
SECRET_ENV = ("SECRET_KEY", "AUTH_CODE_PEPPER", "AGENT_TOKEN")
FORBIDDEN_PRIVILEGES = ("DELETE", "DROP", "CREATE", "TRUNCATE", "ALL PRIVILEGES")
NEEDED_PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "ALTER")
BUILTIN_ROLES = ("SUPER_ADMIN", "ADMIN")
BUILTIN_GROUPS = ("DATA_MGMT", "BIZ_MGMT", "OPS_TOOL", "DEV_TOOL", "OTHER")
GRANT_RE = re.compile(r"^GRANT\s+(.+?)\s+ON\s+(.+?)\s+TO\s+", re.IGNORECASE)
UNMANAGED_APPS = ("auth", "contenttypes", "sessions")       # Django 自带、平台不使用的应用
# 依赖数据库连接的四项检查：数据库连不上时把它们记为不通过
DB_CHECKS = (
    "迁移已全部执行", "初始数据存在", "数据库连接的会话时区是 +08:00", "运行账号的权限里没有 DELETE/DROP/CREATE",
)


class Report:
    """逐项打印并计数。"""

    def __init__(self) -> None:
        self.total = 0
        self.failed = 0

    def ok(self, name: str, detail: str = "") -> None:
        self.total += 1
        print(f"{OK_MARK} {name}" + (f"：{detail}" if detail else ""))

    def fail(self, name: str, reason: str) -> None:
        self.total += 1
        self.failed += 1
        print(f"{FAIL_MARK} {name}：{reason}")


def _reason(exc: BaseException) -> str:
    text = " ".join(f"{type(exc).__name__}: {exc}".split())
    return text[:MAX_REASON] + ("…" if len(text) > MAX_REASON else "")


def setup_django() -> None:
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")
    import django

    django.setup()


# ------------------------------------------------------------------ 环境变量（不依赖 Django）
def check_env(report: Report) -> None:
    missing = [name for name in REQUIRED_ENV if not os.environ.get(name, "").strip()]
    if missing:
        report.fail("环境变量齐全", "缺少或为空：" + "、".join(missing))
    else:
        report.ok("环境变量齐全")
    values = {name: os.environ.get(name, "") for name in SECRET_ENV}
    pairs = itertools.combinations(SECRET_ENV, 2)
    same = [f"{first} 与 {second} 相同" for first, second in pairs if values[first] and values[first] == values[second]]
    if same:
        report.fail("三项密钥互不相同", "；".join(same) + "；用 scripts/gen_secret.py 分别重新生成")
    else:
        report.ok("三项密钥互不相同")


def check_no_ddl_credentials(report: Report) -> None:
    """web、worker、beat 只拿得到运行账号的凭据：发布账号（MYSQL_DDL_*）不得出现在常驻容器的环境里。"""
    names = sorted(key for key in os.environ if key.upper().startswith("MYSQL_DDL"))
    if names:
        report.fail("web/worker/beat 的环境里没有发布账号的凭据", "环境里存在：" + "、".join(names))
    else:
        report.ok("web/worker/beat 的环境里没有发布账号的凭据")


# ------------------------------------------------------------------ 需要加载 Django 的检查
def check_debug(report: Report) -> None:
    from django.conf import settings

    if settings.DEBUG:
        report.fail("DEBUG=False", "DEBUG 为 True：生产环境必须关闭")
    else:
        report.ok("DEBUG=False")


def check_origin(report: Report) -> None:
    from django.conf import settings

    origin = str(settings.PLATFORM_ORIGIN or "")
    if not origin.startswith("https://"):
        report.fail("PLATFORM_ORIGIN 以 https:// 开头", f"当前值以 {origin.split(':', 1)[0] or '（空）'} 开头")
    elif not settings.CSRF_TRUSTED_ORIGINS:
        report.fail("PLATFORM_ORIGIN 以 https:// 开头", "CSRF_TRUSTED_ORIGINS 为空")
    else:
        report.ok("PLATFORM_ORIGIN 以 https:// 开头")


def check_database(report: Report) -> bool:
    from django.db import connection

    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT VERSION(), DATABASE()")
            version, name = cursor.fetchone()
    except Exception as exc:
        report.fail("数据库可连接", _reason(exc))
        return False
    report.ok("数据库可连接", f"MySQL {version}，库 {name}")
    return True


def check_redis(report: Report) -> None:
    from common import cache

    if cache.ping():
        report.ok("Redis 可连接")
    else:
        report.fail("Redis 可连接", "连接失败或超时：核对 REDIS_URL 与实例状态（输出里不显示连接串）")


def _pending_migrations() -> list[str]:
    from django.db import connection
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
    names = [f"{migration.app_label}.{migration.name}" for migration, _done in plan]
    return [name for name in names if name.split(".", 1)[0] not in UNMANAGED_APPS]


def check_migrations(report: Report) -> None:
    try:
        pending = _pending_migrations()
    except Exception as exc:
        report.fail("迁移已全部执行", _reason(exc))
        return
    if pending:
        shown = "、".join(pending[:12]) + ("…" if len(pending) > 12 else "")
        report.fail("迁移已全部执行", f"待执行：{shown}；先执行 docker compose run --rm migrate")
    else:
        report.ok("迁移已全部执行")


def check_init_data(report: Report) -> None:
    from django.db import connection

    from apps.system.services.definitions import PARAMS  # 纯常量，导入时不访问数据库

    name = "初始数据存在"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT code FROM sys_role WHERE is_deleted = 0")
            roles = {str(row[0]) for row in cursor.fetchall()}
            cursor.execute("SELECT code FROM app_group WHERE is_deleted = 0")
            groups = {str(row[0]) for row in cursor.fetchall()}
            cursor.execute("SELECT COUNT(*) FROM sys_config WHERE is_deleted = 0")
            configs = int(cursor.fetchone()[0])
    except Exception as exc:
        report.fail(name, f"读取失败（迁移是否已执行？）：{_reason(exc)}")
        return
    missing = [f"内置角色 {code}" for code in BUILTIN_ROLES if code not in roles]
    missing += [f"预置分组 {code}" for code in BUILTIN_GROUPS if code not in groups]
    if configs < len(PARAMS):
        missing.append(f"系统参数（{configs}/{len(PARAMS)} 项）")
    if missing:
        report.fail(name, "缺少：" + "、".join(missing) + "；执行 python manage.py init_data")
    else:
        report.ok(name, f"内置角色 {len(BUILTIN_ROLES)} 个、预置分组 {len(BUILTIN_GROUPS)} 个、系统参数 {configs} 项")


def check_session_timezone(report: Report) -> None:
    from django.db import connection

    name = "数据库连接的会话时区是 +08:00"
    try:
        with connection.cursor() as cursor:
            # 这里用 NOW() 只是诊断：平台自己的 SQL 里不用它
            cursor.execute(
                "SELECT @@session.time_zone, HOUR(TIMEDIFF(NOW(), UTC_TIMESTAMP())),"
                " MINUTE(TIMEDIFF(NOW(), UTC_TIMESTAMP()))"
            )
            zone, hours, minutes = cursor.fetchone()
    except Exception as exc:
        report.fail(name, _reason(exc))
        return
    if str(zone) == "+08:00" and int(hours) == 8 and int(minutes) == 0:
        report.ok(name, "NOW() 与 UTC 相差 8 小时")
    else:
        report.fail(name, f"会话时区 {zone}，与 UTC 相差 {int(hours)} 小时 {int(minutes)} 分（应为 +08:00）")


def _db_pattern(name: str) -> re.Pattern[str]:
    r"""数据库级授权里的库名支持 _ 与 % 通配（\_ 与 \% 是字面量），换成等价的正则。"""
    parts: list[str] = []
    index = 0
    while index < len(name):
        char = name[index]
        if char == "\\" and index + 1 < len(name):
            parts.append(re.escape(name[index + 1]))
            index += 2
            continue
        parts.append("." if char == "_" else ".*" if char == "%" else re.escape(char))
        index += 1
    return re.compile("".join(parts), re.IGNORECASE)


def _covers_platform_db(scope: str, database: str) -> bool:
    """一条授权的作用域（*.*、`库`.*、`库`.`表`…）是否覆盖平台的库。"""
    scope = scope.strip()
    if scope == "*.*":
        return True
    name = scope.split(".", 1)[0].strip().strip("`")
    return bool(name) and _db_pattern(name).fullmatch(database) is not None


def check_grants(report: Report) -> None:
    from django.conf import settings
    from django.db import connection

    name = "运行账号的权限里没有 DELETE/DROP/CREATE"
    try:
        with connection.cursor() as cursor:
            cursor.execute("SHOW GRANTS FOR CURRENT_USER()")
            lines = [str(row[0]) for row in cursor.fetchall()]
    except Exception as exc:
        report.fail(name, _reason(exc))
        return
    database = str(settings.DATABASES["default"]["NAME"])
    forbidden: set[str] = set()
    needed = set(NEEDED_PRIVILEGES)
    roles: list[str] = []
    for line in lines:
        if " PROXY " in f" {line.upper()} ":
            continue
        match = GRANT_RE.match(line)
        if match is None:
            if line.upper().startswith("GRANT "):         # GRANT `角色` TO `账号`：经角色取得的权限这里看不到
                roles.append(line.split(" TO ")[0][6:].strip())
            continue
        if not _covers_platform_db(match.group(2), database):
            continue
        privileges = {item.strip().upper() for item in match.group(1).split(",")}
        needed -= privileges
        forbidden |= privileges & set(FORBIDDEN_PRIVILEGES)
    if forbidden:
        report.fail(name, "运行账号对平台的库拥有：" + "、".join(sorted(forbidden)))
    elif roles:
        report.fail(name, "账号经角色获得权限（" + "、".join(roles) + "），无法确认其中不含 DELETE、DROP、CREATE")
    elif needed:
        report.fail(name, "运行账号缺少：" + "、".join(sorted(needed)) + "（写入数据与预建访问日志分区需要它们）")
    else:
        report.ok(name, "没有 DELETE、DROP、CREATE，具备 SELECT、INSERT、UPDATE、ALTER")


def check_allowed_hosts(report: Report) -> None:
    from django.conf import settings
    from django.http.request import split_domain_port, validate_host

    name = "平台域名能通过 ALLOWED_HOSTS 校验"
    allowed = [str(item) for item in settings.ALLOWED_HOSTS]
    if not allowed:
        report.fail(name, "ALLOWED_HOSTS 为空")
        return
    wildcard = [item for item in allowed if "*" in item]
    if wildcard:
        report.fail(name, "ALLOWED_HOSTS 不能用通配符：" + "、".join(wildcard))
        return
    origins = [str(item) for item in settings.CSRF_TRUSTED_ORIGINS]
    targets = [(str(settings.PLATFORM_DOMAIN or ""), "PLATFORM_DOMAIN")]
    targets += [(origin, "CSRF_TRUSTED_ORIGINS") for origin in origins]
    rejected = []
    for value, label in targets:
        if not value:
            rejected.append(f"{label} 为空")
            continue
        host = split_domain_port(urlsplit(value).netloc if "://" in value else value)[0]      # IPv6 保留方括号
        if not host or not validate_host(host, allowed):
            rejected.append(f"{label} 里的主机名 {host or '（空）'} 不在 ALLOWED_HOSTS 中")
    if rejected:
        report.fail(name, "；".join(rejected))
    else:
        report.ok(name, "，".join(allowed))


def check_timezone(report: Report) -> None:
    name = "容器时区是北京时间"
    zone = os.environ.get("TZ", "")
    # Django 加载配置后会按 TIME_ZONE 设置进程时区，所以这里的偏移总是北京时间；要看的是容器自己的 TZ
    offset = time.strftime("%z")
    if zone == "Asia/Shanghai" and offset == "+0800":
        report.ok(name, "TZ=Asia/Shanghai，偏移 +0800")
    else:
        report.fail(name, f"TZ={zone or '（未设置）'}，进程时区偏移 {offset or '未知'}（应为 Asia/Shanghai / +0800）")


# ------------------------------------------------------------------ Agent 与片段文件
def _agent_status() -> tuple[dict[str, Any] | None, str | None]:
    """向 Agent 取一次状态（经 nginx_manager 的服务），最多等 AGENT_TIMEOUT 秒。返回 (状态, 失败原因)。"""
    try:
        from apps.nginx_manager.services import nginx_status
    except Exception as exc:
        return None, f"无法加载 Nginx 管理模块：{_reason(exc)}"
    outcome: list[tuple[str, Any]] = []

    def run() -> None:
        try:
            outcome.append(("ok", nginx_status(force=True)))
        except Exception as exc:                        # 例外情况都归为"没取到状态"
            outcome.append(("error", exc))

    # 放在守护线程里等：超时后脚本可以直接退出，不会被对方较长的超时拖住
    worker = threading.Thread(target=run, name="uamp-check-agent", daemon=True)
    worker.start()
    worker.join(AGENT_TIMEOUT)
    if not outcome:
        return None, f"Agent 在 {AGENT_TIMEOUT:.0f} 秒内没有响应"
    kind, value = outcome[0]
    if kind == "error":
        return None, f"查询 Agent 状态出错：{_reason(value)}"
    status = value if isinstance(value, dict) else {}
    if not status.get("reachable"):
        return status, "Agent 不可达：检查 nginx-manager 容器与 AGENT_TOKEN"
    return status, None


def _fragment_state(status: dict[str, Any]) -> tuple[bool | None, str | None]:
    """Agent 状态里关于片段文件的信息：返回 (文件是否存在, 路径)。判断不了时第一项为 None。"""
    fragment = status.get("fragment")
    agent = status.get("agent")
    agent = agent if isinstance(agent, dict) else {}
    path = agent.get("fragment_path") or (fragment.get("path") if isinstance(fragment, dict) else None)
    if isinstance(fragment, dict) and "exists" in fragment:
        return bool(fragment["exists"]), path
    if path and os.path.exists(path):                   # web 容器里通常挂不到这个路径，挂得到时就直接看
        return True, path
    size = status.get("fragment_size")
    if size is None and isinstance(fragment, dict):
        size = fragment.get("size")
    if size is not None:
        return int(size) > 0, path                      # 占位片段也有内容，所以 0 字节等于不存在
    return None, path


def check_agent(report: Report) -> dict[str, Any] | None:
    """Agent socket 可连接：socket 文件存在、能建立连接，并且 Agent 在 3 秒内应答。返回 Agent 状态。"""
    from django.conf import settings

    name = "Agent socket 可连接"
    path = str(settings.AGENT_SOCKET or "")
    try:
        mode = os.stat(path).st_mode
    except OSError as exc:
        report.fail(name, f"socket 文件不可用（{path}）：{_reason(exc)}；请等 nginx-manager 启动后再自检")
        return None
    if not stat.S_ISSOCK(mode):
        report.fail(name, f"{path} 不是 socket 文件")
        return None
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(AGENT_TIMEOUT)
            sock.connect(path)
    except OSError as exc:
        report.fail(name, f"连接 {path} 失败：{_reason(exc)}（运行账号的组需要能连接这个 socket）")
        return None
    status, reason = _agent_status()
    if status is None or reason is not None:
        report.fail(name, f"socket 能连上，但{reason or '取不到状态'}")
        return status
    report.ok(name)
    return status


def check_fragment(report: Report, status: dict[str, Any] | None) -> None:
    """片段文件 /etc/nginx/uamp/uamp.conf 必须存在：Nginx 的站点配置固定引入它，文件不存在时 Nginx 起不来。"""
    name = "片段文件存在"
    if not status:
        report.fail(name, "Agent 不可达，无法确认")
        return
    exists, path = _fragment_state(status)
    if exists is True:
        report.ok(name, path or "")
    elif exists is False:
        report.fail(name, f"片段文件不存在（{path or '路径未知'}）：应先由 nginx-init 写入占位片段，或发布一次配置")
    else:
        report.fail(name, "Agent 的状态里没有片段文件信息，无法确认")


# ------------------------------------------------------------------ 入口
def main() -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")         # 容器里没有 LANG 时也能输出 ✔ / ✘
    report = Report()
    check_env(report)
    try:
        setup_django()
    except Exception as exc:
        report.fail("Django 配置加载", _reason(exc))
        print(f"自检未通过：{report.failed} 项失败，共 {report.total} 项（其余检查依赖 Django 配置，未执行）")
        return 1

    check_debug(report)
    if check_database(report):
        check_migrations(report)
        check_init_data(report)
        check_session_timezone(report)
        check_grants(report)
    else:
        for name in DB_CHECKS:
            report.fail(name, "数据库不可连接，无法检查")
    check_redis(report)
    check_allowed_hosts(report)
    check_timezone(report)
    check_origin(report)
    check_fragment(report, check_agent(report))
    check_no_ddl_credentials(report)

    if report.failed:
        print(f"自检未通过：{report.failed} 项失败，共 {report.total} 项。任何一项不通过都不要继续上线。")
        return 1
    print(f"自检通过：共 {report.total} 项。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
