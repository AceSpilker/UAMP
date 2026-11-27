"""统一响应体：{code, message, data}。"""
import datetime
import decimal
import uuid

from django.core.serializers.json import DjangoJSONEncoder
from django.http import JsonResponse

JSON_DUMPS_PARAMS = {"ensure_ascii": False, "separators": (",", ":")}
JSON_CONTENT_TYPE = "application/json; charset=utf-8"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DATE_FORMAT = "%Y-%m-%d"


class UampJsonEncoder(DjangoJSONEncoder):
    """时间一律输出北京时间字符串（不带时区标记），与 DRF 的 DATETIME_FORMAT 一致。"""

    def default(self, o):
        if isinstance(o, datetime.datetime):
            return o.strftime(DATETIME_FORMAT)
        if isinstance(o, datetime.date):
            return o.strftime(DATE_FORMAT)
        if isinstance(o, decimal.Decimal):
            return int(o) if o == o.to_integral_value() else float(o)
        if isinstance(o, uuid.UUID):
            return str(o)
        if isinstance(o, (set, frozenset)):
            return sorted(o)
        if hasattr(o, "tolist"):                 # numpy 等返回列表的对象
            return o.tolist()
        return super().default(o)


def _json(body: dict, status: int) -> JsonResponse:
    return JsonResponse(
        body,
        status=status,
        encoder=UampJsonEncoder,
        json_dumps_params=JSON_DUMPS_PARAMS,
        content_type=JSON_CONTENT_TYPE,
    )


def ok(data=None, message: str = "ok") -> JsonResponse:
    return _json({"code": 0, "message": message, "data": data}, 200)


def fail(code: int, message: str, data=None, status: int = 400) -> JsonResponse:
    return _json({"code": code, "message": message, "data": data}, status)


def raw_json(body, status: int = 200) -> JsonResponse:
    """不需要统一响应体的场合（探针、导出提示）。"""
    return JsonResponse(body, status=status, encoder=UampJsonEncoder, json_dumps_params=JSON_DUMPS_PARAMS,
                        content_type=JSON_CONTENT_TYPE, safe=isinstance(body, dict))


__all__ = ["DATETIME_FORMAT", "DATE_FORMAT", "JSON_CONTENT_TYPE", "UampJsonEncoder", "fail", "ok", "raw_json"]
