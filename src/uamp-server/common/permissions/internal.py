"""InternalOnly：只接受来自 Nginx 的内部子请求。

后端不对外暴露端口，这里再做一次来源校验：必须带 Nginx 在子请求里设置的 X-Original-URI，
且来源地址落在 Nginx 所在的网段（NGINX_INTERNAL_CIDRS）。不满足时按"接口不存在"返回 404，
外部访问得不到任何关于内部接口存在与否的信息。
"""
from django.conf import settings
from django.http import Http404
from rest_framework.permissions import BasePermission

from ..validators import ip_in_ranges


class InternalOnly(BasePermission):
    def has_permission(self, request, view):
        remote = request.META.get("REMOTE_ADDR", "") or ""
        allowed = (
            "X-Original-URI" in request.headers
            and bool(remote)
            and ip_in_ranges(remote, settings.NGINX_INTERNAL_CIDRS)
        )
        if not allowed:
            raise Http404
        return True
