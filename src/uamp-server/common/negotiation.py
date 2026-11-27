"""内容协商：平台只提供 JSON，不按浏览器的 Accept 头协商。

地址栏直接打开接口地址时 Accept 是 text/html，按默认协商会得到 406；平台接口一律返回 JSON。
带 .json 后缀或 ?format= 参数时保持 DRF 的默认行为。
"""
from django.conf import settings
from rest_framework.negotiation import DefaultContentNegotiation


class JsonOnlyContentNegotiation(DefaultContentNegotiation):
    def negotiate(self, request, renderers, format_suffix=None, **kwargs):
        format_query = getattr(settings, "URL_FORMAT_OVERRIDE", "format")
        if format_suffix or request.query_params.get(format_query):
            return super().negotiate(request, renderers, format_suffix, **kwargs)
        renderer = renderers[0]
        return renderer, renderer.format
