"""Nginx 配置与状态的路由：/api/v1/manage/nginx/…"""
from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import (
    ConfigHistoryViewSet,
    CurrentConfigView,
    ErrorLogView,
    PreviewView,
    PublishView,
    ReloadView,
    RollbackView,
    StatusView,
    ValidateView,
)

router = SimpleRouter()
router.register("config/history", ConfigHistoryViewSet, basename="nginx-config-history")

urlpatterns = []

manage_urlpatterns = [
    path("nginx/", include([
        path("status/", StatusView.as_view()),
        path("config/preview/", PreviewView.as_view()),
        path("config/validate/", ValidateView.as_view()),
        path("config/publish/", PublishView.as_view()),
        path("config/rollback/", RollbackView.as_view()),
        path("config/current/", CurrentConfigView.as_view()),
        path("", include(router.urls)),             # config/history/、config/history/{id}/、config/history/{id}/diff/
        path("reload/", ReloadView.as_view()),
        path("error-log/", ErrorLogView.as_view()),
    ])),
]
