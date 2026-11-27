"""系统参数与工作台的路由。管理员、角色的接口在 apps.admin_user.urls。"""
from django.urls import path

from .views import ConfigsView, DashboardOverviewView

urlpatterns = []

manage_urlpatterns = [
    path("configs/", ConfigsView.as_view({"get": "list", "put": "update"})),
    path("dashboard/overview/", DashboardOverviewView.as_view()),
]
