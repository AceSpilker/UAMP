"""访问日志接口的测试：时间范围必填（10001）、筛选条件、导出 CSV（表头 / BOM / 公式转义）。

访问日志只追加：测试数据一律 bulk_create（save() 被模型禁止）。行不关联应用模型（application_id 是
普通 bigint 列），不需要建应用。查询与导出都不经过 Redis。
"""
from __future__ import annotations

import io
from datetime import timedelta

import pytest
from django.utils import timezone
from openpyxl import load_workbook

from apps.audit.models import RESULT_ALLOW, RESULT_ERROR, RESULT_FORBIDDEN, RESULT_UNAUTHORIZED, AccessLog
from apps.monitor.services.access_log_query import XLSX_COLUMNS
from conftest import api_url, login

pytestmark = pytest.mark.django_db

LIST_URL = api_url("logs/access/")
EXPORT_URL = api_url("logs/access/export/")
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def make_logs(now) -> None:
    """四行日志：三个应用、四种访问结果。按时间从旧到新创建——采集按文件顺序入库、id 随 request_time
    递增（接口按 id 排序等价于按请求时间排序），测试数据必须遵守同一不变量。"""
    base = now.replace(second=0, microsecond=0)
    rows = [
        AccessLog(  # 3 小时前的 401：没有会话与授权码；路径以 = 开头（导出时要做公式转义）
            request_time=base - timedelta(hours=3), app_code="FIN", method="GET", path="=cmd|' /c calc'!A0",
            status_code=401, request_ms=3, ip="10.0.0.10", user_agent="curl/8.0", result=RESULT_UNAUTHORIZED,
        ),
        AccessLog(  # 应用 1 的 200
            request_time=base - timedelta(hours=1), application_id=1, app_code="DATA", method="GET",
            path="/data/api/a", status_code=200, request_ms=12, ip="10.0.0.8", user_agent="Chrome",
            result=RESULT_ALLOW,
        ),
        AccessLog(  # 应用 2 的 403
            request_time=base - timedelta(minutes=30), application_id=2, app_code="OA", method="POST",
            path="/oa/list?x=1", status_code=403, request_ms=25, ip="10.0.0.9", user_agent=None,
            result=RESULT_FORBIDDEN,
        ),
        AccessLog(  # 最新的 500：应用 1
            request_time=base - timedelta(minutes=10), application_id=1, app_code="DATA", method="GET",
            path="/data/api/b", status_code=500, request_ms=180, ip="10.0.0.8", user_agent="Chrome",
            result=RESULT_ERROR,
        ),
    ]
    AccessLog.objects.bulk_create(rows)


def window(now, *, hours: int = 24) -> dict[str, str]:
    """覆盖最近 hours 小时的时间范围（北京时间字符串）。"""
    end = now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    return {"start_time": (end - timedelta(hours=hours)).strftime(TIME_FORMAT), "end_time": end.strftime(TIME_FORMAT)}


def body_of(resp) -> bytes:
    """测试客户端对文件流的响应：流式响应要自己拼出内容。"""
    return b"".join(resp.streaming_content) if getattr(resp, "streaming", False) else resp.content


def csv_lines(body: bytes) -> list[str]:
    """BOM 之后的 CSV 按行拆开（\r\n 结尾）。"""
    text = body[len(b"\xef\xbb\xbf"):].decode("utf-8")
    return text.rstrip("\r\n").split("\r\n")


# ------------------------------------------------------------------ 时间范围必填
def test_time_range_is_required(admin_client, db):
    make_logs(timezone.now())
    resp = admin_client.get(LIST_URL)
    assert (resp.status_code, resp.json()["code"]) == (400, 10001)
    fields = [item["field"] for item in resp.json()["data"]["errors"]]
    assert "time_range" in fields


def test_start_and_end_must_come_together(admin_client, db):
    now = timezone.now()
    make_logs(now)
    resp = admin_client.get(LIST_URL, {"start_time": window(now)["start_time"]})
    assert (resp.status_code, resp.json()["code"]) == (400, 10001)
    assert any(item["field"] == "time_range" for item in resp.json()["data"]["errors"])
    too_long = {"start_time": "2026-01-01 00:00:00", "end_time": "2026-08-01 00:00:00"}
    resp = admin_client.get(LIST_URL, too_long)
    assert (resp.status_code, resp.json()["code"]) == (400, 10001)             # 跨度超过 90 天
    resp = admin_client.get(LIST_URL, {"recent_hours": 0})
    assert (resp.status_code, resp.json()["code"]) == (400, 10001)


def test_recent_hours_is_accepted(admin_client, db):
    make_logs(timezone.now())
    resp = admin_client.get(LIST_URL, {"recent_hours": 24})
    assert resp.status_code == 200
    assert resp.json()["data"]["total"] == 4


# ------------------------------------------------------------------ 列表与筛选
def test_list_orders_newest_first_and_paginates(admin_client, db):
    now = timezone.now()
    make_logs(now)
    resp = admin_client.get(LIST_URL, window(now))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert (data["total"], data["page"], data["page_size"]) == (4, 1, 20)
    times = [item["request_time"] for item in data["list"]]
    assert times == sorted(times, reverse=True)                                # 最新的在前
    assert set(data["list"][0]) == {
        "id", "request_time", "session_id", "code_id", "application_id", "app_code", "method", "path",
        "status_code", "request_ms", "ip", "user_agent", "result",
    }
    assert (data["list"][0]["status_code"], data["list"][0]["app_code"]) == (500, "DATA")


def test_filters_narrow_the_result(admin_client, db):
    now = timezone.now()
    make_logs(now)
    params = window(now)

    def total(**extra) -> int:
        return admin_client.get(LIST_URL, {**params, **extra}).json()["data"]["total"]

    assert total(application_id=1) == 2
    assert total(result="error") == 1
    assert total(method="get") == 3                                            # 方法大小写不敏感
    assert total(method="post") == 1
    assert total(status_code=403) == 1
    assert total(ip="10.0.0.9") == 1
    assert total(path="/data/api") == 2                                        # 路径前缀匹配
    assert total(result="forbidden", application_id=2) == 1
    assert total(application_id=999) == 0
    resp = admin_client.get(LIST_URL, {**params, "result": "bogus"})
    assert (resp.status_code, resp.json()["code"]) == (400, 10001)


def test_time_range_filters_out_old_rows(admin_client, db):
    now = timezone.now()
    make_logs(now)
    resp = admin_client.get(LIST_URL, window(now, hours=2))
    assert resp.json()["data"]["total"] == 3                                   # 3 小时前的那行不在范围内


# ------------------------------------------------------------------ 导出 Excel
def _load_workbook(resp):
    """导出的 xlsx 内容解析成工作表（流式响应先拼成完整字节）。"""
    body = b"".join(resp.streaming_content)
    return load_workbook(io.BytesIO(body)).active


def test_export_header_and_rows(admin_client, db):
    now = timezone.now()
    make_logs(now)
    resp = admin_client.get(EXPORT_URL, window(now))
    assert resp.status_code == 200
    assert resp["Content-Type"].startswith(
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    assert "attachment" in resp["Content-Disposition"] and "uamp-access-log-" in resp["Content-Disposition"]
    assert resp["Content-Disposition"].endswith('.xlsx"')                  # Excel 文件名
    assert resp["Cache-Control"] == "no-store"
    ws = _load_workbook(resp)
    assert [c.value for c in ws[1][:2]] == ["ID", "请求时间"]               # 表头首两列
    assert [c.value for c in ws[1][-1:]] == ["访问结果"]
    assert ws.max_row == 5                                                 # 表头 + 4 行
    assert ws.auto_filter.ref == f"A1:M{ws.max_row}"                       # 13 列自动筛选
    assert ws.freeze_panes == "A2"                                         # 冻结表头
    row = {XLSX_COLUMNS[i][0]: ws.cell(row=2, column=i + 1).value for i in range(len(XLSX_COLUMNS))}
    assert (row["访问结果"], row["应用编码"], row["状态码"]) == ("error", "DATA", "500")
    assert ws["A1"].font.b is True and ws["A1"].fill.fgColor.rgb.endswith("5B6CFF")


def test_export_neutralizes_formula_prefixes(admin_client, db):
    """以 = 开头的路径在导出里加单引号，Excel 不会把它当公式执行。"""
    now = timezone.now()
    make_logs(now)
    ws = _load_workbook(admin_client.get(EXPORT_URL, window(now)))
    paths = [ws.cell(row=r, column=8).value for r in range(2, ws.max_row + 1)]
    assert "'=cmd|' /c calc'!A0" in paths


def test_export_respects_the_time_range(admin_client, db):
    now = timezone.now()
    make_logs(now)
    ws = _load_workbook(admin_client.get(EXPORT_URL, window(now, hours=2)))
    assert ws.max_row == 4                                                 # 表头 + 3 行


# ------------------------------------------------------------------ 权限
def test_access_log_needs_its_permission_point(make_admin, db):
    now = timezone.now()
    make_logs(now)
    viewer = make_admin(permissions=["monitor:health:view"])
    client = login(viewer.username)
    for url in (LIST_URL, EXPORT_URL):
        resp = client.get(url, window(now))
        assert (resp.status_code, resp.json()["code"]) == (403, 10006)
