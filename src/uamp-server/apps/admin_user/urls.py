"""管理员认证与管理员、角色 的路由。

- urlpatterns：挂在 /api/v1/admin/auth/ 下（csrf、login、logout、me、password），后台会话 Cookie 认证；
- manage_urlpatterns：挂在 /api/v1/manage/ 下（admins/……、roles/……），后台会话 + CSRF + 角色权限点。

用 SimpleRouter：与 DefaultRouter 的路径完全一致（都以 / 结尾），只是不注册 API 根视图，
避免多个 app 各自的 DefaultRouter 在 /api/v1/manage/ 下重复注册根路由。
"""
from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    AdminViewSet,
    CsrfView,
    LoginView,
    LogoutView,
    MeView,
    PasswordView,
    RoleViewSet,
)

urlpatterns = [
    path("csrf/", CsrfView.as_view(), name="admin-csrf"),
    path("login/", LoginView.as_view(), name="admin-login"),
    path("logout/", LogoutView.as_view(), name="admin-logout"),
    path("me/", MeView.as_view(), name="admin-me"),
    path("password/", PasswordView.as_view(), name="admin-password"),
]

admin_router = SimpleRouter()
admin_router.register("admins", AdminViewSet, basename="admin")

role_router = SimpleRouter()
role_router.register("roles", RoleViewSet, basename="role")

manage_urlpatterns = [
    path("", include(admin_router.urls)),
    path("", include(role_router.urls)),
]
