"""生产配置：敏感项与部署项全部取自环境变量，缺失时启动即失败。"""
from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403

DEBUG = False

REQUIRED = {
    "SECRET_KEY": SECRET_KEY,  # noqa: F405
    "AUTH_CODE_PEPPER": AUTH_CODE_PEPPER,  # noqa: F405
    "AGENT_TOKEN": AGENT_TOKEN,  # noqa: F405
    "MYSQL_PASSWORD": DATABASES["default"]["PASSWORD"],  # noqa: F405
    "REDIS_URL": REDIS_URL,  # noqa: F405
}
missing = sorted(name for name, value in REQUIRED.items() if not value)
if missing:
    raise ImproperlyConfigured("生产环境缺少必需的环境变量: " + ", ".join(missing))

# 三项密钥各自独立生成，互不相同
if len({SECRET_KEY, AUTH_CODE_PEPPER, AGENT_TOKEN}) != 3:  # noqa: F405
    raise ImproperlyConfigured("SECRET_KEY、AUTH_CODE_PEPPER、AGENT_TOKEN 必须互不相同")

if len(AUTH_CODE_PEPPER.encode()) < 32 or len(AGENT_TOKEN.encode()) < 32:  # noqa: F405
    raise ImproperlyConfigured("AUTH_CODE_PEPPER 与 AGENT_TOKEN 至少需要 32 字节的随机值")

if not ALLOWED_HOSTS:  # noqa: F405
    raise ImproperlyConfigured("生产环境必须通过 ALLOWED_HOSTS 指定平台域名")
if not CSRF_TRUSTED_ORIGINS:  # noqa: F405
    raise ImproperlyConfigured("生产环境必须通过 CSRF_TRUSTED_ORIGINS 指定平台的 HTTPS 地址")
if not PLATFORM_ORIGIN.startswith("https://"):  # noqa: F405
    raise ImproperlyConfigured("PLATFORM_ORIGIN 必须以 https:// 开头：平台只提供 HTTPS")
