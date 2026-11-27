"""审计的路由：操作日志。访问日志、健康检查的路由在 apps.monitor.urls。"""
from django.urls import path

from .views import OperationLogDetailView, OperationLogListView

urlpatterns = []

manage_urlpatterns = [
    path("logs/operations/", OperationLogListView.as_view()),
    path("logs/operations/<int:pk>/", OperationLogDetailView.as_view()),
]
