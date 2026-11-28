"""通用小工具：Excel 导出、JSON 读取。

导出统一为带样式的 .xlsx（openpyxl write_only 流式写入临时文件，再分块下发，
十万行也不会占内存）。样式与平台主题一致：主题色表头（白字加粗、冻结首行、
自动筛选）、数据区斑马纹、逐列设计宽度；单元格一律按文本写入——防止公式注入，
也避免 Excel 把长数字、时间自动转格式。
"""
from __future__ import annotations

import json
import os
import tempfile

from django.http import HttpResponse, StreamingHttpResponse
from openpyxl import Workbook
from openpyxl.cell import WriteOnlyCell
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..responses.json import JSON_CONTENT_TYPE

# 样式常量：与前端主题（--u-primary #5b6cff）一致
HEADER_FILL = PatternFill("solid", fgColor="5B6CFF")
HEADER_FONT = Font(name="Microsoft YaHei", size=11, bold=True, color="FFFFFF")
BODY_FONT = Font(name="Microsoft YaHei", size=10.5, color="333333")
ZEBRA_FILL = PatternFill("solid", fgColor="F3F5FF")
LEFT_CENTER = Alignment(horizontal="left", vertical="center", wrap_text=False)
CENTER = Alignment(horizontal="center", vertical="center", wrap_text=False)
XLSX_CONTENT_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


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


def _neutralize(cell) -> str:
    """防公式注入：以 = + - @ 制表符开头的文本前面加一个单引号（Excel 按文本展示）。"""
    if cell is None:
        return ""
    text = str(cell)
    if text[:1] in ("=", "+", "-", "@", "\t", "\r"):
        text = "'" + text
    return text


def xlsx_response(
    rows,
    columns: list[tuple[str, int]],
    filename: str,
    *,
    sheet_name: str = "导出数据",
) -> HttpResponse:
    """导出带样式的 .xlsx。

    rows：可迭代的行（每行是与 columns 等长的值列表，生成器也可以）；
    columns：(列名, 设计宽度) 列表——宽度按"半角字符数"给，中文按 2 倍估；
    filename：下载文件名（.xlsx 结尾）。

    write_only 模式逐行写入临时文件（十万行不占内存），随后分块流式下发。
    write_only 不支持随机访问单元格：样式全部通过 WriteOnlyCell 在 append 前挂好。
    """
    with tempfile.NamedTemporaryFile(suffix=".xlsx", delete=False) as tmp:
        tmp_path = tmp.name

    try:
        wb = Workbook(write_only=True)
        ws = wb.create_sheet(sheet_name[:31])
        ws.freeze_panes = "A2"
        ws.sheet_view.showGridLines = False
        for index, (_label, width) in enumerate(columns, start=1):
            ws.column_dimensions[get_column_letter(index)].width = max(10, min(46, width))

        header_cells = []
        for label, _width in columns:
            cell = WriteOnlyCell(ws, value=_neutralize(label))
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = CENTER
            header_cells.append(cell)
        ws.append(header_cells)

        total_rows = 1
        zebra = False
        for row in rows:
            cells = []
            for value in row:
                cell = WriteOnlyCell(ws, value=_neutralize(value))
                cell.font = BODY_FONT
                cell.alignment = LEFT_CENTER
                if zebra:
                    cell.fill = ZEBRA_FILL
                cells.append(cell)
            ws.append(cells)
            total_rows += 1
            zebra = not zebra

        ws.auto_filter.ref = f"A1:{get_column_letter(len(columns))}{total_rows}"
        wb.save(tmp_path)

        def stream():
            with open(tmp_path, "rb") as handle:
                while chunk := handle.read(256 * 1024):
                    yield chunk
            os.remove(tmp_path)

        response = StreamingHttpResponse(stream(), content_type=XLSX_CONTENT_TYPE)
        response["Content-Disposition"] = f'attachment; filename="{filename}"'
        response["Cache-Control"] = "no-store"
        return response
    except BaseException:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)
        raise


__all__ = ["JSON_CONTENT_TYPE", "request_json", "xlsx_response"]
