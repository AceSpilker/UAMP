"""应用的路由：manage_urlpatterns 挂在 /api/v1/manage/ 下（apps/…）。"""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import ApplicationViewSet

router = SimpleRouter()
router.register("", ApplicationViewSet, basename="application")

urlpatterns = []
manage_urlpatterns = [path("apps/", include(router.urls))]
