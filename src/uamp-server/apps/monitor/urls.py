"""监控的路由：健康检查、Nginx 状态、访问日志。操作日志的路由在 apps.audit.urls。"""
from django.urls import path

from .views import (
    AccessLogExportView,
    AccessLogListView,
    AppHealthRecordsView,
    AppsHealthView,
    NginxStatusView,
)

urlpatterns = []

manage_urlpatterns = [
    path("monitor/apps/health/", AppsHealthView.as_view()),
    path("monitor/apps/<int:app_id>/health-records/", AppHealthRecordsView.as_view()),
    path("monitor/nginx/", NginxStatusView.as_view()),
    path("logs/access/", AccessLogListView.as_view()),
    path("logs/access/export/", AccessLogExportView.as_view()),
]
