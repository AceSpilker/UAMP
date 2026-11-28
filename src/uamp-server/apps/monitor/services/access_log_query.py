"""访问日志页的查询与导出：查询参数 → audit 的查询服务；结果 → 列表数据或 Excel 文件流。

access_log 表属于 audit，这里不直接读它：筛选与取行都经 apps.audit.services。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from django.http import HttpResponse
from django.utils import timezone

from apps.audit.services import access_log_rows, filter_access_logs
from common.utils.export import xlsx_response

EXPORT_MAX_ROWS = 100_000          # 单次导出最多 10 万行
# 导出列与列表接口的字段一致（除 request_time 在导出里叫"请求时间"）；宽度按半角字符数设计
XLSX_COLUMNS = [
    ("ID", 12),
    ("请求时间", 20),
    ("会话ID", 12),
    ("授权码ID", 12),
    ("应用ID", 10),
    ("应用编码", 16),
    ("请求方法", 10),
    ("请求路径", 34),
    ("状态码", 10),
    ("耗时（毫秒）", 14),
    ("来源IP", 16),
    ("浏览器信息", 42),
    ("访问结果", 12),
]


def export_access_logs_xlsx(query: dict[str, Any], *, now: datetime | None = None) -> HttpResponse:
    """按筛选条件导出 Excel（最多 10 万行）：write_only 逐行写临时文件，不占内存。

    query 是 AccessLogQuerySerializer 校验后的数据。
    """
    now = now or timezone.now()
    queryset = filter_access_logs(query, now=now)[:EXPORT_MAX_ROWS]
    return xlsx_response(
        access_log_rows(queryset),
        XLSX_COLUMNS,
        f"uamp-access-log-{now:%Y%m%d%H%M%S}.xlsx",
        sheet_name="访问日志",
    )


__all__ = ["EXPORT_MAX_ROWS", "XLSX_COLUMNS", "export_access_logs_xlsx"]
