"""访问日志页的查询与导出：查询参数 → audit 的查询服务；结果 → 列表数据或 CSV 文件流。

access_log 表属于 audit，这里不直接读它：筛选与取行都经 apps.audit.services。
"""
from __future__ import annotations

import csv
import io
from collections.abc import Iterable, Iterator
from datetime import datetime
from typing import Any

from django.http import StreamingHttpResponse
from django.utils import timezone

from apps.audit.services import access_log_rows, filter_access_logs

EXPORT_MAX_ROWS = 100_000          # 单次导出最多 10 万行
# 列与列表接口的字段一致（除 request_time 在导出里叫"请求时间"）
CSV_HEADER = [
    "ID", "请求时间", "会话ID", "授权码ID", "应用ID", "应用编码", "请求方法", "请求路径",
    "状态码", "耗时（毫秒）", "来源IP", "浏览器信息", "访问结果",
]
_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def _neutralize(cell: Any) -> str:
    """防止公式注入：以 = + - @ 或制表符、回车开头的单元格前面加一个单引号（请求路径、UA 来自外部输入）。"""
    if cell is None:
        return ""
    text = str(cell)
    return "'" + text if text[:1] in _FORMULA_PREFIXES else text


def _csv_chunks(rows: Iterable[tuple], header: list[str]) -> Iterator[bytes]:
    """逐行生成 CSV 内容：UTF-8 BOM 在最前面，Excel 直接打开不乱码。"""
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")

    def encode(values: Iterable[Any]) -> bytes:
        buffer.seek(0)
        buffer.truncate()
        writer.writerow([_neutralize(value) for value in values])
        return buffer.getvalue().encode("utf-8")

    yield b"\xef\xbb\xbf"
    yield encode(header)
    for row in rows:
        yield encode(row)


def export_access_logs_csv(query: dict[str, Any], *, now: datetime | None = None) -> StreamingHttpResponse:
    """按筛选条件导出 CSV（最多 10 万行）：边查边输出，不把全部行放进内存。

    query 是 AccessLogQuerySerializer 校验后的数据。
    """
    now = now or timezone.now()
    queryset = filter_access_logs(query, now=now)[:EXPORT_MAX_ROWS]
    response = StreamingHttpResponse(
        _csv_chunks(access_log_rows(queryset), CSV_HEADER), content_type="text/csv; charset=utf-8",
    )
    response["Content-Disposition"] = f'attachment; filename="uamp-access-log-{now:%Y%m%d%H%M%S}.csv"'
    response["Cache-Control"] = "no-store"
    response["X-Accel-Buffering"] = "no"           # 前面的 Nginx 不缓冲，边生成边下发
    return response


__all__ = ["CSV_HEADER", "EXPORT_MAX_ROWS", "export_access_logs_csv"]
