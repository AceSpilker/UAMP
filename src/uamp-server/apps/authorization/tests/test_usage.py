"""授权使用记录接口：列表字段（掩码、失败原因、关联会话的起止时间）、筛选与导出。

使用记录通过 record_usage 直接构造（验证行为本身由 test_verify 覆盖），这里聚焦查询与导出。
"""
import io

import pytest
from openpyxl import load_workbook

from apps.authorization.services.usage import record_usage
from apps.permission.models import AuthSession
from apps.permission.services.session import hash_token
from common.utils.time import format_dt, now
from conftest import api_url, login

from .conftest import UA, minutes

pytestmark = pytest.mark.django_db

USAGE_URL = api_url("auth-usage/")


def make_session(ip: str = "10.0.0.8") -> AuthSession:
    """造一条会话记录，供成功记录的 session_started_at / session_ended_at 使用。"""
    current = now()
    return AuthSession.objects.create(
        token_hash=hash_token(f"token-{current.timestamp()}-{ip}"), code_id=0, duration_minutes=120,
        ip=ip, user_agent=UA[:512], device="Chrome 131 / Windows 10", last_seen_at=current,
        expires_at=minutes(120),
    )


@pytest.fixture
def records(make_code):
    """一成一败两条记录：失败的是"授权码不存在"（只有 5 位掩码），成功关联会话。"""
    code, _plain = make_code(name="合作伙伴-A")
    session = make_session("10.0.0.8")
    success = record_usage(code=code, code_hint=code.code_hint, result="success", ip="10.0.0.8", user_agent=UA,
                           session_id=session.pk)
    unknown = record_usage(code=None, code_hint="ABCDE", result="failed", reason=20001, ip="10.0.0.9", user_agent=UA)
    disabled = record_usage(code=code, code_hint=code.code_hint, result="failed", reason=20002, ip="10.0.0.9",
                            user_agent=UA)
    return code, session, success, unknown, disabled


def get_json(client, url: str, expected: int = 200) -> dict:
    resp = client.get(url)
    assert resp.status_code == expected, resp.content
    return resp.json()


def test_list_fields(admin_client, records) -> None:
    _code, session, success, unknown, _disabled = records
    data = get_json(admin_client, USAGE_URL)["data"]
    assert data["total"] == 3
    item = data["list"][0]                                   # 默认按时间倒序：最后写入的在前
    assert set(item) == {
        "id", "created_at", "code_id", "code_name", "code_hint", "result", "reason", "ip", "user_agent", "device",
        "session_id", "session_started_at", "session_ended_at",
    }
    assert item["result"] == "failed" and item["reason"] == 20002         # 原因是数字错误码
    assert item["code_name"] == "合作伙伴-A" and item["code_hint"].endswith("-*****")

    rows = {row["id"]: row for row in data["list"]}
    success_row = rows[success.pk]
    assert success_row["result"] == "success" and success_row["reason"] is None
    assert success_row["session_id"] == session.pk
    assert success_row["session_started_at"] == format_dt(session.created_at)   # 会话开始时间取自会话记录
    assert success_row["session_ended_at"] is None                              # 会话还没有结束

    unknown_row = rows[unknown.pk]
    assert unknown_row["code_id"] is None and unknown_row["code_name"] is None
    assert unknown_row["code_hint"] == "ABCDE-*****"                            # 不存在的授权码只保留 5 位掩码
    assert unknown_row["session_id"] is None and unknown_row["ip"] == "10.0.0.9"


def test_filters(admin_client, records) -> None:
    code, _session, success, unknown, disabled = records

    only_failed = get_json(admin_client, f"{USAGE_URL}?result=failed")["data"]
    assert only_failed["total"] == 2 and {row["id"] for row in only_failed["list"]} == {unknown.pk, disabled.pk}
    assert get_json(admin_client, f"{USAGE_URL}?result=success")["data"]["list"][0]["id"] == success.pk
    assert get_json(admin_client, f"{USAGE_URL}?result=ok", expected=400)["code"] == 10001

    by_reason = get_json(admin_client, f"{USAGE_URL}?reason=20001")["data"]
    assert by_reason["total"] == 1 and by_reason["list"][0]["id"] == unknown.pk
    assert get_json(admin_client, f"{USAGE_URL}?reason=abc", expected=400)["code"] == 10001

    by_code = get_json(admin_client, f"{USAGE_URL}?code_id={code.pk}")["data"]
    assert by_code["total"] == 2 and unknown.pk not in {row["id"] for row in by_code["list"]}
    assert get_json(admin_client, f"{USAGE_URL}?code_id=xx", expected=400)["code"] == 10001

    assert get_json(admin_client, f"{USAGE_URL}?ip=10.0.0.9")["data"]["total"] == 2

    assert get_json(admin_client, f"{USAGE_URL}?keyword=合作伙伴")["data"]["total"] == 2     # 授权码名称
    assert get_json(admin_client, f"{USAGE_URL}?keyword=10.0.0.9")["data"]["total"] == 2    # IP 也能搜到

    window = f"start_time={format_dt(minutes(-60))}&end_time={format_dt(minutes(60))}"
    assert get_json(admin_client, f"{USAGE_URL}?{window}")["data"]["total"] == 3
    assert get_json(admin_client, f"{USAGE_URL}?end_time=2020-01-01 00:00:00")["data"]["total"] == 0
    assert get_json(admin_client, f"{USAGE_URL}?start_time=2020/01/01", expected=400)["code"] == 10001


def test_export_xlsx(admin_client, records) -> None:
    _code, session, _success, _unknown, _disabled = records
    ended_at = now()
    AuthSession.objects.filter(pk=session.pk).update(status="ended", ended_at=ended_at)

    resp = admin_client.get(f"{USAGE_URL}export/")
    assert resp.status_code == 200
    assert resp["Content-Type"] == "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    assert "attachment" in resp["Content-Disposition"] and resp["Content-Disposition"].endswith('.xlsx"')
    ws = load_workbook(io.BytesIO(b"".join(resp.streaming_content))).active
    header = [c.value for c in ws[1]]
    assert header[:5] == ["时间", "授权码ID", "授权码名称", "掩码", "结果"]
    assert ws.max_row == 4                                      # 表头 + 3 条记录
    texts = [str(c.value) for row in ws.iter_rows() for c in row]
    assert "合作伙伴-A" in texts and "20001" in texts
    assert format_dt(ended_at) in texts                         # 会话结束时间在导出里
    assert ws.freeze_panes == "A2" and ws.auto_filter.ref       # 冻结表头 + 自动筛选


def test_list_requires_permission(make_admin, records) -> None:
    member = make_admin(permissions=("app:application:list",))
    member_client = login(member.username)
    resp = member_client.get(USAGE_URL)
    assert resp.status_code == 403 and resp.json()["code"] == 10006     # 没有 auth:usage:list（PERM-001）

    exporter = make_admin(permissions=("auth:usage:list",))
    exporter_client = login(exporter.username)
    assert get_json(exporter_client, USAGE_URL)["data"]["total"] == 3
    resp = exporter_client.get(f"{USAGE_URL}export/")                   # 有列表权限但没有导出权限
    assert resp.status_code == 403 and resp.json()["code"] == 10006
