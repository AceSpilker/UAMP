"""总路由：/api/v1/ 下四组接口（管理员认证、门户、内部、管理）；/healthz、/readyz。

各 app 的 urls.py 按组导出路由片段：urlpatterns 挂在该 app 自己的前缀下，manage_urlpatterns 挂在
/api/v1/manage/ 下。内部接口（/api/v1/internal/）只供 Nginx 子请求，来源不合法时由权限类返回 404。
"""
from django.urls import include, path

from apps.admin_user.urls import manage_urlpatterns as admin_manage
from apps.admin_user.urls import urlpatterns as admin_auth
from apps.app_group.urls import manage_urlpatterns as app_group_manage
from apps.application.urls import manage_urlpatterns as application_manage
from apps.audit.urls import manage_urlpatterns as audit_manage
from apps.authorization.urls import manage_urlpatterns as authorization_manage
from apps.monitor.urls import manage_urlpatterns as monitor_manage
from apps.nginx_manager.urls import manage_urlpatterns as nginx_manage
from apps.permission.urls import urlpatterns as internal_auth
from apps.portal.urls import urlpatterns as portal
from apps.proxy.urls import manage_urlpatterns as proxy_manage
from apps.system.urls import manage_urlpatterns as system_manage
from common.health import healthz, readyz

urlpatterns = [
    path("healthz", healthz, name="healthz"),
    path("readyz", readyz, name="readyz"),

    # 管理员认证：后台会话 Cookie
    path("api/v1/admin/auth/", include(admin_auth)),
    # 门户：授权会话 Cookie；验证与平台公开信息两个接口匿名
    path("api/v1/portal/", include(portal)),
    # 内部鉴权：仅 Nginx 子请求，外部访问一律 404（Nginx 上另有同名前缀直接返回 404）
    path("api/v1/internal/auth/", include(internal_auth)),
    # 管理：后台会话 Cookie + CSRF + 角色权限点
    path("api/v1/manage/", include([
        *application_manage,
        *app_group_manage,
        *authorization_manage,
        *proxy_manage,
        *nginx_manage,
        *monitor_manage,
        *audit_manage,
        *admin_manage,
        *system_manage,
    ])),
]
