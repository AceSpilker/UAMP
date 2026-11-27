"""操作日志的测试：写入（脱敏、截断、失败不影响业务）、查询（默认 30 天）、列表与详情接口。

写入用例里 request 用 RequestFactory 构造；查询与接口用测试库（db 夹具），不经过 Redis。
"""
from __future__ import annotations

import json
from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.test import RequestFactory
from django.utils import timezone

import apps.audit.services.operation_log as operation_log
from apps.audit.models import OperationLog
from apps.audit.services import filter_operation_logs, get_operation_log, write_operation_log
from common.context import clear_trace_id, set_trace_id
from common.exceptions.errors import NOT_FOUND, BizError
from conftest import api_url, login

pytestmark = pytest.mark.django_db

LIST_URL = api_url("logs/operations/")
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
LIST_FIELDS = {
    "id", "created_at", "admin_id", "username", "module", "action", "target_type", "target_id", "description",
    "method", "path", "result", "status_code", "error_message", "ip", "duration_ms", "trace_id",
}


def make_log(**fields) -> OperationLog:
    values = {
        "module": "app", "action": "app.create", "description": "新增应用 DATA_SYS",
        "result": "success", "status_code": 200,
    }
    values.update(fields)
    return OperationLog.objects.create(**values)


def post_request(path: str = "/api/v1/manage/apps/") -> object:
    request = RequestFactory().post(path, data={"name": "新应用"}, content_type="application/json")
    request.trace_id = "TID1234567890ABCDEF"
    request.META["HTTP_X_REAL_IP"] = "203.0.113.9"        # 本机直连可信：取 Nginx 传来的真实来源
    return request


# ------------------------------------------------------------------ 写入
def test_write_takes_request_context():
    log = write_operation_log(
        request=post_request(), admin_id=7, username="bo", module="app", action="app.create",
        target_type="app", target_id=12, description="新增应用 DATA_SYS",
    )
    assert log is not None
    assert (log.admin_id, log.username, log.module, log.action) == (7, "bo", "app", "app.create")
    assert (log.target_type, log.target_id) == ("app", "12")     # target_id 统一存成字符串
    assert (log.method, log.path) == ("POST", "/api/v1/manage/apps/")
    assert (log.ip, log.trace_id) == ("203.0.113.9", "TID1234567890ABCDEF")
    assert (log.result, log.status_code) == ("success", 0)


def test_write_masks_sensitive_params():
    params = {"username": "bo", "password": "Plain#123", "token": "jwt...", "nested": {"secret": "x", "keep": 1}}
    log = write_operation_log(module="auth", action="auth.login", params=params)
    stored = json.loads(log.params)
    assert stored["username"] == "bo" and stored["nested"]["keep"] == 1
    assert stored["password"] == "***" and stored["token"] == "***"
    assert stored["nested"]["secret"] == "***"


def test_write_accepts_pre_masked_string_params():
    log = write_operation_log(module="auth", action="auth.login", params='{"code":"已脱敏"}')
    assert log.params == '{"code":"已脱敏"}'
    assert write_operation_log(module="auth", action="x", params=None).params is None


def test_write_normalizes_result_and_truncates_to_column_widths():
    # 路径与链路标识没有入参，来自请求：超长的也必须截到列宽
    request = RequestFactory().post("/" + "p" * 600)
    request.trace_id = "t" * 100
    log = write_operation_log(
        request=request, username="u" * 100, module="m" * 100, action="a" * 100, description="d" * 600,
        result="error", status_code=502, error_message="e" * 600, target_type="tt" * 100, target_id=99,
    )
    assert (len(log.username), len(log.module), len(log.action), len(log.description)) == (64, 32, 64, 512)
    assert (len(log.path), len(log.error_message), len(log.trace_id), len(log.target_type)) == (512, 512, 32, 64)
    assert log.result == "failed" and log.status_code == 502


def test_write_without_request_reads_the_trace_context():
    try:
        set_trace_id("CTX0000000000000000000000000042")
        log = write_operation_log(module="app", action="app.update")
        assert log.trace_id == "CTX0000000000000000000000000042"
    finally:
        clear_trace_id()


def test_write_never_raises():
    def boom(**kwargs):
        raise RuntimeError("db down")

    original = operation_log.OperationLog
    try:
        operation_log.OperationLog = SimpleNamespace(objects=SimpleNamespace(create=boom))
        assert write_operation_log(module="app", action="app.create") is None
    finally:
        operation_log.OperationLog = original


# ------------------------------------------------------------------ 查询
def test_filter_defaults_to_the_recent_thirty_days():
    recent = make_log(action="app.create")
    old = make_log(action="app.old")
    OperationLog.objects.filter(pk=old.pk).update(created_at=timezone.now() - timedelta(days=40))
    assert [row.pk for row in filter_operation_logs({})] == [recent.pk]         # 默认只看最近 30 天，新的在前
    span = {"start_time": timezone.now() - timedelta(days=50), "end_time": timezone.now() + timedelta(minutes=1)}
    assert {row.pk for row in filter_operation_logs(span)} == {recent.pk, old.pk}   # 显式给范围时能看到旧行


def test_filter_by_module_action_admin_and_keyword():
    first = make_log(module="app", action="app.create", admin_id=700001, username="bo")
    second = make_log(
        module="nginx", action="nginx.publish", admin_id=800001, username="op", description="发布配置",
        path="/api/v1/manage/nginx/",
    )
    # 第三种模块，不参与上面的筛选
    make_log(module="auth", action="auth.login", admin_id=900001, description="updated")

    assert [row.pk for row in filter_operation_logs({"module": "app"})] == [first.pk]
    assert [row.pk for row in filter_operation_logs({"action": "nginx.publish"})] == [second.pk]
    assert [row.pk for row in filter_operation_logs({"admin_id": 700001})] == [first.pk]
    assert {row.pk for row in filter_operation_logs({"keyword": "新增应用"})} == {first.pk}   # 说明参与模糊匹配
    assert {row.pk for row in filter_operation_logs({"keyword": "op"})} == {second.pk}       # 用户名也参与
    assert {row.pk for row in filter_operation_logs({"keyword": "manage/nginx"})} == {second.pk}
    assert [row.pk for row in filter_operation_logs({"result": "failed"})] == []
    with pytest.raises(BizError):
        get_operation_log(999999)


def test_get_operation_log():
    log = make_log()
    assert get_operation_log(log.pk).pk == log.pk
    with pytest.raises(BizError) as caught:
        get_operation_log(log.pk + 1000000)
    assert caught.value.code == NOT_FOUND


# ------------------------------------------------------------------ 接口
def test_operation_log_list_api(admin_client):
    # admin_id 用测试里不可能撞上的大数值：登录日志的管理员 id 是夹具管理员的自增主键
    make_log(module="app", action="app.create", admin_id=700001, username="bo")
    make_log(module="nginx", action="nginx.publish", admin_id=800001, username="op", description="发布配置",
             path="/api/v1/manage/nginx/")
    make_log(module="app", action="app.update", admin_id=900001)

    resp = admin_client.get(LIST_URL)
    assert resp.status_code == 200
    data = resp.json()["data"]
    # 登录成功也会写一条操作日志（由登录服务写入），所以总数用数据库里的实际行数对照
    assert (data["page"], data["page_size"]) == (1, 20)
    assert data["total"] == OperationLog.objects.count()
    item = data["list"][0]
    assert set(item) == LIST_FIELDS
    assert "params" not in item                                                # 参数只在详情里给

    assert admin_client.get(LIST_URL, {"module": "app"}).json()["data"]["total"] == 2
    assert admin_client.get(LIST_URL, {"keyword": "bo"}).json()["data"]["total"] == 1         # 用户名参与模糊匹配
    assert admin_client.get(LIST_URL, {"keyword": "manage/nginx"}).json()["data"]["total"] == 1
    assert admin_client.get(LIST_URL, {"admin_id": 900001}).json()["data"]["total"] == 1
    resp = admin_client.get(LIST_URL, {"start_time": "2026-13-01 00:00:00"})
    assert (resp.status_code, resp.json()["code"]) == (400, 10001)
    resp = admin_client.get(LIST_URL, {"result": "bogus"})
    assert (resp.status_code, resp.json()["code"]) == (400, 10001)


def test_operation_log_detail_api(admin_client):
    # 脱敏发生在写入时（test_write_masks_sensitive_params 覆盖）：这里存的是已脱敏后的参数
    stored = {"name": "新应用", "password": "***"}
    log = make_log(params=json.dumps(stored))
    resp = admin_client.get(api_url(f"logs/operations/{log.pk}/"))
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert set(body) == {*LIST_FIELDS, "params"}
    assert body["params"] == stored                                            # 详情里是解析回对象的 JSON
    resp = admin_client.get(api_url("logs/operations/999999/"))
    assert (resp.status_code, resp.json()["code"]) == (404, 10002)


def test_operation_log_needs_its_permission_point(make_admin):
    viewer = make_admin(permissions=["monitor:health:view"])
    client = login(viewer.username)
    resp = client.get(LIST_URL)
    assert (resp.status_code, resp.json()["code"]) == (403, 10006)
