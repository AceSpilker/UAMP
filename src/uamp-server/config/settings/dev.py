"""本地开发配置：DEBUG 打开、Cookie 不带 Secure、Agent 可以走 TCP、外部实例有本地默认值。

本地调试走 http://localhost，所以这里允许两项例外（关闭 Cookie 的 Secure、不解析 X-Forwarded-Proto）；
生产环境一律使用 config.settings.prod。
"""
import sys

from .base import *  # noqa: F403
from .base import BASE_DIR, env_list, env_str

DEBUG = True

if not SECRET_KEY:  # noqa: F405
    SECRET_KEY = "dev-only-insecure-key-do-not-use-in-production"

if not ALLOWED_HOSTS:  # noqa: F405
    ALLOWED_HOSTS = ["localhost", "127.0.0.1", "[::1]", "0.0.0.0"]

# 前端开发服务（vite 默认 3006；本机 3006 常被其他项目占用，备用 3106）代理 /api 到后端：Origin 校验按它来
if not CSRF_TRUSTED_ORIGINS:  # noqa: F405
    CSRF_TRUSTED_ORIGINS = [
        "http://localhost:3006",
        "http://127.0.0.1:3006",
        "http://localhost:3106",
        "http://127.0.0.1:3106",
    ]
if not PLATFORM_DOMAIN:  # noqa: F405
    PLATFORM_DOMAIN = "localhost"
if not PLATFORM_ORIGIN:  # noqa: F405
    PLATFORM_ORIGIN = "http://localhost:3006"

SESSION_COOKIE_SECURE = False
CSRF_COOKIE_SECURE = False
SECURE_PROXY_SSL_HEADER = None

# 本地 runserver 是每请求一个线程：CONN_MAX_AGE>0 的持久化连接会随线程死亡失去回收时机，
# 跑一天就能占满共享 MySQL 的连接池（实测 51 个）。开发环境一律即用即关；生产保持 60s 复用。
CONN_MAX_AGE = 0

# 授权码与会话令牌的哈希密钥：本地开发用固定值，便于重复运行；生产必须由环境变量提供
if not AUTH_CODE_PEPPER:  # noqa: F405
    AUTH_CODE_PEPPER = "dev-only-pepper-do-not-use-in-production"

# 没有 Nginx 在前面时，鉴权接口的直接调用来自本机
NGINX_INTERNAL_CIDRS = env_list("NGINX_INTERNAL_CIDRS", "127.0.0.0/8,::1/128")

# 采集任务读取的访问日志文件（本地联调时把 Nginx 的日志目录指向这里）
NGINX_ACCESS_LOG_PATH = env_str("NGINX_ACCESS_LOG_PATH", str(BASE_DIR / "logs" / "uamp-access.json"))

LOG_JSON = env_bool("LOG_JSON", False)  # noqa: F405
if "pytest" in sys.argv or "PYTEST_CURRENT_TEST" in __import__("os").environ:
    # 接口测试时日志太多会淹没失败信息
    LOGGING["root"]["level"] = "WARNING"  # noqa: F405
