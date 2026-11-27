"""通用小工具：CSV 导出、JSON 读取。"""
from __future__ import annotations

import csv
import io
import json

from django.http import HttpResponse

from ..responses.json import JSON_CONTENT_TYPE


def request_json(request) -> dict:
    """读取 JSON 请求体；不是 JSON 对象时返回空字典（由序列化器给出字段级错误）。"""
    if request.content_type and "json" not in request.content_type and "javascript" not in request.content_type:
        return {}
    try:
        data = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        from ..exceptions.errors import param_error

        raise param_error("", "请求体不是合法的 JSON") from None
    if not isinstance(data, dict):
        from ..exceptions.errors import param_error

        raise param_error("", "请求体必须是 JSON 对象") from None
    return data


def csv_response(rows, header: list[str], filename: str) -> HttpResponse:
    """导出 CSV：带 UTF-8 BOM（Excel 直接打开不乱码），一行一条记录。

    防止公式注入：以 = + - @ 制表符 开头的单元格前面加一个单引号。
    """
    buffer = io.StringIO()
    buffer.write("\ufeff")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow(header)
    for row in rows:
        writer.writerow([_neutralize(cell) for cell in row])
    response = HttpResponse(buffer.getvalue(), content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    response["Cache-Control"] = "no-store"
    return response


def _neutralize(cell) -> str:
    if cell is None:
        return ""
    text = str(cell)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        text = "'" + text
    return text


__all__ = ["JSON_CONTENT_TYPE", "csv_response", "request_json"]
