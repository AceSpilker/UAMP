"""门户接口 的路由（挂在 /api/v1/portal/ 下）。

- platform、verify、logout：匿名（verify 与 logout 的 Origin 校验由后台守卫中间件完成）；
- session、renew、apps：要求授权会话（Cookie uamp_session）。
"""
from django.urls import path

from .views import AppsView, LogoutView, PlatformView, RenewView, SessionView, VerifyView

urlpatterns = [
    path("platform/", PlatformView.as_view(), name="portal-platform"),
    path("verify/", VerifyView.as_view(), name="portal-verify"),
    path("session/", SessionView.as_view(), name="portal-session"),
    path("renew/", RenewView.as_view(), name="portal-renew"),
    path("logout/", LogoutView.as_view(), name="portal-logout"),
    path("apps/", AppsView.as_view(), name="portal-apps"),
]
manage_urlpatterns = []
