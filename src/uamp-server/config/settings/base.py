"""公共配置：应用注册、数据库、缓存、Cookie、DRF、时区。

部署相关与敏感项全部取自环境变量，这里不出现任何真实取值。
导入阶段不访问数据库与 Redis，首个请求、首个任务才连接。
"""
import os
from pathlib import Path

from celery.schedules import crontab
from django.core.exceptions import ImproperlyConfigured
from kombu import Queue

BASE_DIR = Path(__file__).resolve().parent.parent.parent

# 首个超级管理员之外的数据（内置角色、预置分组、系统参数）由 init_data 幂等写入
PLATFORM_VERSION = "V1.1"


def env_str(name: str, default: str = "") -> str:
    return os.environ.get(name, default).strip()


def env_list(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name)
    raw = default if raw is None else raw
    return [item.strip() for item in raw.split(",") if item.strip()]


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or not raw.strip():
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ImproperlyConfigured(f"环境变量 {name} 必须是整数") from exc


# 本地开发可以用纯 Python 的 PyMySQL 代替需要编译的 mysqlclient（MYSQL_CLIENT=pymysql）
if os.environ.get("MYSQL_CLIENT", "").strip().lower() == "pymysql":
    try:
        import pymysql

        pymysql.install_as_MySQLdb()
    except ImportError as exc:  # pragma: no cover - 只在环境不完整时触发
        raise ImproperlyConfigured("MYSQL_CLIENT=pymysql 时需要安装 PyMySQL") from exc

SECRET_KEY = env_str("SECRET_KEY")
DEBUG = env_bool("DEBUG", False)
ALLOWED_HOSTS = env_list("ALLOWED_HOSTS")
CSRF_TRUSTED_ORIGINS = env_list("CSRF_TRUSTED_ORIGINS")

# 平台对外的地址：Origin 校验、回跳地址生成都以它为准，不取自请求
PLATFORM_DOMAIN = env_str("PLATFORM_DOMAIN") or (ALLOWED_HOSTS[0] if ALLOWED_HOSTS else "")
PLATFORM_ORIGIN = env_str("PLATFORM_ORIGIN") or (CSRF_TRUSTED_ORIGINS[0] if CSRF_TRUSTED_ORIGINS else "")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "apps.system",
    "apps.admin_user",
    "apps.app_group",
    "apps.application",
    "apps.authorization",
    "apps.permission",
    "apps.portal",
    "apps.proxy",
    "apps.nginx_manager",
    "apps.monitor",
    "apps.audit",
]

# Django 自带的 auth_group、auth_permission、django_session 等表平台不使用：迁移与同步建表都排除，
# 平台的库里只有自己的 16 张表（见 common/db.py 的路由）
MIGRATION_MODULES = {
    "auth": None,
    "contenttypes": None,
    "sessions": None,
}
DATABASE_ROUTERS = ["common.db.UampRouter"]

MIDDLEWARE = [
    "common.middleware.trace_id.TraceIdMiddleware",                      # 最前：链路标识，并在请求结束时清理线程上下文
    "django.middleware.security.SecurityMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "common.middleware.admin_guard.AdminGuardMiddleware",                 # 认证之后：后台 IP 名单、Origin 校验
    "common.middleware.operation_log.OperationLogMiddleware",             # 最后：写操作自动记操作日志
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {"context_processors": [
            "django.template.context_processors.request",
            "django.contrib.auth.context_processors.auth",
        ]},
    },
]

ASGI_APPLICATION = "config.asgi.application"
WSGI_APPLICATION = "config.wsgi.application"

# ---------- 管理员账号与会话 ----------
AUTH_USER_MODEL = "admin_user.Admin"
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "apps.admin_user.validators.LetterDigitValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
]

# 后台会话：服务端保存（Redis），Cookie 名与路径是固定配置，不开放为参数
SESSION_ENGINE = "common.sessions"
SESSION_COOKIE_NAME = "uamp_admin_session"
SESSION_COOKIE_PATH = "/api/v1"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Strict"
SESSION_COOKIE_SECURE = True                    # 平台只提供 HTTPS
SESSION_COOKIE_AGE = 60 * 30                    # 30 分钟无操作过期
SESSION_SAVE_EVERY_REQUEST = True               # 每次请求都刷新过期时间
SESSION_EXPIRE_AT_BROWSER_CLOSE = False

CSRF_COOKIE_NAME = "csrftoken"
# 路径必须是 /：SPA 的页面在 /admin/*、/portal 等路径下，前端要用 document.cookie 读它放进请求头；
# 若限定在 /api/v1，页面文档读不到这个 Cookie，CSRF 头永远是空的（会话 Cookie 限定 /api/v1 没有这个问题）
CSRF_COOKIE_PATH = "/"
CSRF_COOKIE_HTTPONLY = False                    # 前端读出后放进 X-CSRFToken 请求头
CSRF_COOKIE_SAMESITE = "Strict"
CSRF_COOKIE_SECURE = True
CSRF_COOKIE_AGE = 60 * 60 * 24 * 14
CSRF_USE_SESSIONS = False
CSRF_FAILURE_VIEW = "common.exceptions.handlers.csrf_failure"

# ---------- HTTPS 相关的固定配置 ----------
# TLS 在 Nginx 终止，后端收到的是 Nginx 转发的明文请求；Nginx 用 $scheme 覆盖 X-Forwarded-Proto
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
SECURE_REFERRER_POLICY = "strict-origin-when-cross-origin"
# 跳转与 HSTS 都由 Nginx 负责（要连同应用代理的响应一起加），后端不开启
SECURE_SSL_REDIRECT = False
SECURE_HSTS_SECONDS = 0

# ---------- 时间与时区：全平台统一北京时间 ----------
USE_TZ = False                                  # 存不带时区的本地时间：库里看到的直接是北京时间
TIME_ZONE = "Asia/Shanghai"
USE_I18N = False

# ---------- 外部 MySQL（平台专用的库） ----------
MYSQL_OPTIONS = {
    "charset": "utf8mb4",
    "init_command": "SET time_zone = '+08:00'",  # 会话级设置，不动共享实例的全局时区
}
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.mysql",
        "NAME": env_str("MYSQL_DATABASE", "uamp"),
        "USER": env_str("MYSQL_USER", "uamp"),
        "PASSWORD": env_str("MYSQL_PASSWORD"),
        "HOST": env_str("MYSQL_HOST", "127.0.0.1"),
        "PORT": env_str("MYSQL_PORT", "3306"),
        "CONN_MAX_AGE": 60,                      # 到外部实例新建连接要 30–40ms，进程内复用
        "OPTIONS": MYSQL_OPTIONS,
        "TEST": {"CHARSET": "utf8mb4", "COLLATION": "utf8mb4_0900_ai_ci"},
    },
}
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# 平台自己的缓存封装直接使用 Redis（common/cache.py），Django 的缓存框架保持一个本地占位后端
CACHES = {
    "default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"},
}
REDIS_URL = env_str("REDIS_URL", "redis://127.0.0.1:6379/0")

# ---------- 密钥（投产之后都不能更换） ----------
AUTH_CODE_PEPPER = env_str("AUTH_CODE_PEPPER")

# ---------- Nginx Agent ----------
AGENT_SOCKET = env_str("AGENT_SOCKET", "/run/uamp-agent/agent.sock")
AGENT_BASE_URL = env_str("AGENT_BASE_URL")      # 仅开发环境使用：经 TCP 调用本机的 Agent
AGENT_TOKEN = env_str("AGENT_TOKEN")
AGENT_TIMEOUT_SECONDS = 60.0
AGENT_CONNECT_TIMEOUT_SECONDS = 3.0

# 内部鉴权接口只接受来自 Nginx 所在网段的请求
NGINX_INTERNAL_CIDRS = env_list("NGINX_INTERNAL_CIDRS", "10.254.0.0/24")
# Agent 的硬边界（与编排文件传给 Agent 的值相同）：后台的系统参数只能在这个范围内收紧
NGINX_UPSTREAM_ALLOWLIST_HARD = env_list(
    "NGINX_UPSTREAM_ALLOWLIST", "10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,127.0.0.0/8"
)
NGINX_UPSTREAM_DOMAIN_ALLOWLIST_HARD = env_list("NGINX_UPSTREAM_DOMAIN_ALLOWLIST")
# 平台自身的入口地址：代理规则不得指向它们，避免 Nginx 把请求代理给自己。
# 默认由平台域名与入口端口推出（宿主机映射端口、Nginx 容器自己的名字与回环地址）；需要时用 NGINX_SELF_TARGETS 追加
NGINX_SELF_TARGETS = env_list("NGINX_SELF_TARGETS")
HTTP_PORT = env_str("HTTP_PORT", "80")
HTTPS_PORT = env_str("HTTPS_PORT", "443")


def _default_self_targets() -> list[str]:
    from urllib.parse import urlsplit

    targets = list(NGINX_SELF_TARGETS)
    domain = PLATFORM_DOMAIN if "://" in PLATFORM_DOMAIN else "//" + PLATFORM_DOMAIN
    host = (urlsplit(domain).hostname or "").strip("[]")
    if host:
        targets += [f"{host}:{HTTPS_PORT}", f"{host}:{HTTP_PORT}"]
    targets += [
        f"nginx:{HTTPS_PORT}",
        f"nginx:{HTTP_PORT}",
        f"127.0.0.1:{HTTPS_PORT}",
        f"127.0.0.1:{HTTP_PORT}",
    ]
    seen, unique = set(), []
    for item in targets:
        if item not in seen:
            seen.add(item)
            unique.append(item)
    return unique


SELF_TARGETS = _default_self_targets()
NGINX_ACCESS_LOG_PATH = env_str("NGINX_ACCESS_LOG_PATH", "/var/log/uamp/uamp-access.json")

# 请求体上限：图标不超过 256KB，其余都是小 JSON；应用的文件上传走 Nginx，不经过后端
DATA_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024
FILE_UPLOAD_MAX_MEMORY_SIZE = 1024 * 1024

# ---------- DRF ----------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["common.authentication.AdminSessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_PAGINATION_CLASS": "common.pagination.StandardPagination",
    "PAGE_SIZE": 20,
    "EXCEPTION_HANDLER": "common.exceptions.handlers.exception_handler",
    "DEFAULT_CONTENT_NEGOTIATION_CLASS": "common.negotiation.JsonOnlyContentNegotiation",
    "DATETIME_FORMAT": "%Y-%m-%d %H:%M:%S",
    # 入参只接受不带时区的北京时间。DRF 默认接受带偏移量的 ISO 8601 写法并换成 UTC 再存
    "DATETIME_INPUT_FORMATS": ["%Y-%m-%d %H:%M:%S"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": [
        "rest_framework.parsers.JSONParser",
        "rest_framework.parsers.MultiPartParser",
        "rest_framework.parsers.FormParser",
    ],
    "DEFAULT_FILTER_BACKENDS": ["django_filters.rest_framework.DjangoFilterBackend"],
    "DEFAULT_THROTTLE_CLASSES": [],
    "DEFAULT_THROTTLE_RATES": {},
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "UNAUTHENTICATED_USER": "django.contrib.auth.models.AnonymousUser",
    "DEFAULT_LANGUAGE": "zh-hans",
}

# ---------- Celery ----------
CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = "cache+memory://"
CELERY_TASK_IGNORE_RESULT = True
CELERY_TIMEZONE = "Asia/Shanghai"                # 定时任务的时刻按北京时间解释
CELERY_ENABLE_UTC = False
CELERY_BROKER_TRANSPORT_OPTIONS = {"global_keyprefix": "uamp:"}   # 平台写入 Redis 的键都带 uamp: 前缀
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True
CELERY_BROKER_CONNECTION_TIMEOUT = 5
CELERY_BROKER_POOL_LIMIT = 4
# 队列用 kombu.Queue 对象（字典形状 Celery 不认）；io 队列跑网络探测等阻塞任务
CELERY_TASK_DEFAULT_QUEUE = "default"
CELERY_TASK_QUEUES = (
    Queue("default", routing_key="default"),
    Queue("io", routing_key="io"),
)
# 按任务名把阻塞型任务放进 io 队列；其余任务留在 default
CELERY_TASK_ROUTES = {
    "monitor.check_app_health": {"queue": "io"},
    "audit.ship_access_log": {"queue": "io"},
    "audit.mark_access_log": {"queue": "io"},
    "application.probe_app_icons": {"queue": "io"},
    "application.probe_app_icon": {"queue": "io"},
}
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 300
CELERY_TASK_SOFT_TIME_LIMIT = 240
CELERY_BEAT_SCHEDULE = {
    # 健康检查按系统参数 health.check_interval_seconds 生效：每 10 秒看一眼是否到了下一次派发的时刻
    "health-tick": {
        "task": "monitor.health_tick",
        "schedule": 10.0,
        "options": {"queue": "default"},
    },
    "ship-access-log": {
        "task": "audit.ship_access_log",
        "schedule": 30.0,
        "options": {"queue": "io"},
    },
    "expire-sessions": {
        "task": "authorization.expire_sessions",
        "schedule": 60.0,
    },
    "cleanup-data": {
        "task": "system.cleanup_data",
        "schedule": crontab(hour=3, minute=0),
    },
    "mark-access-log": {
        "task": "audit.mark_access_log",
        "schedule": crontab(hour=3, minute=20),
        "options": {"queue": "io"},
    },
    "maintain-partitions": {
        "task": "system.maintain_partitions",
        "schedule": crontab(hour=3, minute=30, day_of_month=1),
    },
    "probe-app-icons": {
        "task": "application.probe_app_icons",
        "schedule": crontab(hour=3, minute=40),
        "options": {"queue": "io"},
    },
}

# ---------- 日志：输出到标准输出，生产为 JSON，每条带 trace_id ----------
LOG_JSON = env_bool("LOG_JSON", not DEBUG)
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "filters": {
        "trace": {"()": "common.logging.TraceIdFilter"},
        "require_debug_true": {"()": "django.utils.log.RequireDebugTrue"},
    },
    "formatters": {
        "json": {"()": "common.logging.JsonFormatter"},
        "plain": {"format": "%(asctime)s %(levelname)s [%(name)s] %(message)s"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "filters": ["trace"],
            "formatter": "json" if LOG_JSON else "plain",
        },
    },
    "root": {"handlers": ["console"], "level": env_str("LOG_LEVEL", "INFO")},
    "loggers": {
        "django.server": {"handlers": ["console"], "level": "WARNING", "propagate": False},
        "django.request": {"level": "WARNING"},
        "celery": {"level": "INFO"},
        "django.db.backends": {"level": "WARNING"},
    },
}
