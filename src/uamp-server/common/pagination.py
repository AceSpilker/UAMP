"""统一分页：?page=1&page_size=20 → data = {list, total, page, page_size}。

page_size 最大 100；页码或每页条数不是合法整数时返回 10001（字段级错误）；
页码超出范围时返回空列表而不是 404。
"""
from django.core.paginator import EmptyPage
from rest_framework.pagination import PageNumberPagination

from .exceptions.errors import param_error
from .responses.json import JsonResponse, ok

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


class _EmptyPage:
    """页码超出范围：没有数据，但保留 paginator 以返回总数。"""

    def __init__(self, paginator):
        self.paginator = paginator

    def __iter__(self):
        return iter(())


class StandardPagination(PageNumberPagination):
    page_size = DEFAULT_PAGE_SIZE
    page_query_param = "page"
    page_size_query_param = "page_size"
    max_page_size = MAX_PAGE_SIZE
    template = None                                  # 纯 JSON 接口，不渲染浏览模板

    def get_page_size(self, request) -> int:
        raw = request.query_params.get(self.page_size_query_param)
        if raw is None or raw == "":
            return self.page_size
        try:
            size = int(raw)
        except (TypeError, ValueError):
            raise param_error(self.page_size_query_param, "每页条数必须是整数") from None
        if size < 1 or size > self.max_page_size:
            raise param_error(self.page_size_query_param, f"每页条数在 1 到 {self.max_page_size} 之间") from None
        return size

    def get_page_number(self, request, paginator=None) -> int:
        raw = request.query_params.get(self.page_query_param, "1")
        if raw in self.last_page_strings and paginator is not None:
            return max(paginator.num_pages, 1)
        try:
            number = int(raw)
        except (TypeError, ValueError):
            raise param_error(self.page_query_param, "页码必须是整数") from None
        if number < 1:
            raise param_error(self.page_query_param, "页码从 1 开始") from None
        return number

    def paginate_queryset(self, queryset, request, view=None) -> list:
        self.request = request
        page_size = self.get_page_size(request)
        self.paginator = self.django_paginator_class(queryset, page_size)
        self._page_number = self.get_page_number(request, self.paginator)
        try:
            self.page = self.paginator.page(self._page_number)
        except EmptyPage:
            self.page = _EmptyPage(self.paginator)
        return list(self.page)

    def get_paginated_response(self, data) -> JsonResponse:
        return ok({
            "list": data,
            "total": self.paginator.count,
            "page": self._page_number,
            "page_size": self.get_page_size(self.request),
        })

    def get_paginated_response_schema(self, schema):  # pragma: no cover - 兼容 DRF 内部调用
        return {"type": "object"}


def paginate(request, queryset, serializer=None) -> JsonResponse:
    """给没有继承泛型视图的接口用：分页后返回统一响应体。

    serializer 传入时用它序列化当前页（many=True），否则直接输出查询集里的字典。
    """
    paginator = StandardPagination()
    rows = paginator.paginate_queryset(queryset, request)
    if serializer is not None:
        rows = serializer(rows, many=True).data
    return paginator.get_paginated_response(rows)


def paginate_data(request, items: list) -> dict:
    """给已经取到内存的列表分页（例如 Agent 返回的结果），返回统一的数据体。"""
    paginator = StandardPagination()
    page_size = paginator.get_page_size(request)
    number = paginator.get_page_number(request)
    start = (number - 1) * page_size
    return {"list": items[start:start + page_size], "total": len(items), "page": number, "page_size": page_size}


def page_params(request) -> tuple[int, int]:
    """只取分页参数（供自己拼查询的接口使用）：(页码, 每页条数)。"""
    paginator = StandardPagination()
    return paginator.get_page_number(request), paginator.get_page_size(request)


__all__ = ["DEFAULT_PAGE_SIZE", "MAX_PAGE_SIZE", "StandardPagination", "page_params", "paginate", "paginate_data"]
