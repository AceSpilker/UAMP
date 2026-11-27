"""代理规则的路由：manage_urlpatterns 挂在 /api/v1/manage/ 下（proxy-rules/…）。

用 SimpleRouter：接口路径都以 / 结尾，且不像 DefaultRouter 那样多出一个 API 根视图。
"""

from django.urls import include, path
from rest_framework.routers import SimpleRouter

from .views import ProxyRuleViewSet

router = SimpleRouter()
router.register("", ProxyRuleViewSet, basename="proxy-rule")

urlpatterns = []
manage_urlpatterns = [path("proxy-rules/", include(router.urls))]
