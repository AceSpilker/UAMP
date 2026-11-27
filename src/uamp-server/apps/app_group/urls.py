"""应用分组与应用菜单管理的路由：manage_urlpatterns 挂在 /api/v1/manage/ 下。

- app-groups/、app-groups/{id}/、app-groups/sort/（SimpleRouter，路径以 / 结尾）
- portal-menus/（GET / PUT）
"""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import AppGroupViewSet, PortalMenuView

router = SimpleRouter()
router.register("", AppGroupViewSet, basename="app-group")

urlpatterns = []
manage_urlpatterns = [
    path("app-groups/", include(router.urls)),
    path("portal-menus/", PortalMenuView.as_view()),
]
