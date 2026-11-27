"""内部鉴权接口 的路由（挂在 /api/v1/internal/auth/ 下）。

Nginx 站点配置里 auth_request 代理到 /api/v1/internal/auth/verify（不带末尾斜杠），error_page 的两个命名
location 代理到 …/unauthenticated 与 …/forbidden（rewrite 之后同样不带末尾斜杠）。这里带不带末尾斜杠都接受，
子请求不会被 CommonMiddleware 重定向（auth_request 只把 2xx 当作通过，301 会被当成错误）。
"""
from django.urls import re_path

from .views import AuthVerifyView, forbidden, unauthenticated

urlpatterns = [
    re_path(r"^verify/?$", AuthVerifyView.as_view(), name="internal-auth-verify"),
    re_path(r"^unauthenticated/?$", unauthenticated, name="internal-auth-unauthenticated"),
    re_path(r"^forbidden/?$", forbidden, name="internal-auth-forbidden"),
]
manage_urlpatterns = []
