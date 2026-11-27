"""授权码、使用记录 的路由（挂在 /api/v1/manage/ 下）。

- /manage/auth-codes/……：授权码管理（列表、生成、详情、编辑、删除、启用、禁用、延期、重新签发、
  强制下线、授权分配、会话列表）；
- /manage/auth-usage/、/manage/auth-usage/export/：使用记录的列表与导出。

用 SimpleRouter：与 DefaultRouter 的路径完全一致（都以 / 结尾），只是不注册 API 根视图，
避免多个 app 各自的 DefaultRouter 在 /api/v1/manage/ 下重复注册根路由。
"""
from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import AuthCodeViewSet, AuthUsageViewSet

code_router = SimpleRouter()
code_router.register("auth-codes", AuthCodeViewSet, basename="auth-code")

usage_router = SimpleRouter()
usage_router.register("auth-usage", AuthUsageViewSet, basename="auth-usage")

urlpatterns = []
manage_urlpatterns = [
    path("", include(code_router.urls)),
    path("", include(usage_router.urls)),
]
