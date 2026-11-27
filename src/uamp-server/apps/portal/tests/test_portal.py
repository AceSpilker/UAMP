"""门户接口：平台公开信息、验证授权码并下发 Cookie、会话与续期心跳、退出、门户菜单。

验证与退出接口要求 Origin（后台守卫中间件），测试统一带 HTTP_ORIGIN=http://testserver。
"""
from unittest import mock
from urllib.parse import quote

import pytest
from rest_framework.test import APIClient

from apps.authorization.services.code import generate
from apps.permission.models import AuthSession

pytestmark = pytest.mark.django_db

ORIGIN = "http://testserver"
BASE = "/api/v1/portal/"
PLATFORM_URL = BASE + "platform/"
VERIFY_URL = BASE + "verify/"
SESSION_URL = BASE + "session/"
RENEW_URL = BASE + "renew/"
LOGOUT_URL = BASE + "logout/"
APPS_URL = BASE + "apps/"


def do_verify(client, plain: str, *, redirect: str | None = None, origin: str | None = ORIGIN, **extra):
    path = VERIFY_URL if redirect is None else f"{VERIFY_URL}?redirect={quote(redirect, safe='')}"
    kwargs = {**extra}
    if origin is not None:
        kwargs["HTTP_ORIGIN"] = origin
    return client.post(path, {"code": plain}, format="json", **kwargs)


def login_session(client, make_app, make_rule, make_code, *, name="合作伙伴-A"):
    """建一个已授权应用并完成验证，返回 (授权码, 明文, 响应 data)。"""
    app = make_app(code="DATA_SYS", name="数据管理系统")
    make_rule(app, "/data")
    code, plain = make_code(apps=[app], name=name)
    resp = do_verify(client, plain)
    assert resp.status_code == 200, resp.content
    return code, plain, resp.json()["data"]


# ------------------------------------------------------------------ 平台公开信息
def test_platform_is_anonymous(client) -> None:
    resp = client.get(PLATFORM_URL)
    assert resp.status_code == 200
    body = resp.json()
    assert body["code"] == 0
    data = body["data"]
    assert set(data) == {"name", "name_en", "logo", "default_locale", "icp_number", "icp_link", "police_record_number",
                         "police_record_url"}
    assert data["name"] == "UAMP 统一应用管理平台"          # 系统参数 platform.name 的默认值
    assert data["default_locale"] == "zh-CN"
    assert data["icp_number"] and data["icp_link"]          # 页脚的备案信息


# ------------------------------------------------------------------ 验证授权码
def test_verify_creates_session_and_sets_cookie(client, make_app, make_rule, make_code) -> None:
    code, _plain, data = login_session(client, make_app, make_rule, make_code)

    assert data["redirect"] == "/portal"                    # 未带 redirect 参数时进入默认门户页面
    session = data["session"]
    assert set(session) == {"name", "logged_in_at", "expires_at", "last_seen_at", "duration_minutes", "ip", "device",
                            "app_count"}
    assert session["name"] == "合作伙伴-A" and session["app_count"] == 1
    assert session["duration_minutes"] == code.session_duration_minutes

    saved = client.cookies.get("uamp_session")
    assert saved is not None and saved.value                # 测试客户端已保存会话 Cookie

    detail = client.get(SESSION_URL).json()["data"]         # Cookie 随后续请求发送
    assert detail["name"] == "合作伙伴-A" and detail["app_count"] == 1


def test_verify_cookie_flags(make_app, make_rule, make_code) -> None:
    """AUTH-001：Set-Cookie 的属性是 HttpOnly、Secure、SameSite=Lax、Path=/。"""
    app = make_app(code="DATA_SYS")
    make_rule(app, "/data")
    _code, plain = make_code(apps=[app])

    fresh = APIClient()                                     # DEBUG 环境下 Secure 关闭，生产为 True
    resp = do_verify(fresh, plain)
    morsel = resp.cookies["uamp_session"]
    assert morsel["httponly"] in (True, "True")             # 页面脚本读不到
    assert morsel["samesite"] == "Lax"                      # 从外部链接点进应用时 Cookie 仍然随请求发送
    assert morsel["path"] == "/"
    assert int(morsel["max-age"]) > 0                       # Cookie 存活期等于会话剩余有效期


def test_verify_redirect_target(client, make_app, make_rule, make_code) -> None:
    _code, plain, _data = login_session(client, make_app, make_rule, make_code)

    deep = do_verify(client, plain, redirect="/data/list?page=2")
    assert deep.json()["data"]["redirect"] == "/data/list?page=2"       # 站内路径原样采用（AUTH-030）

    for evil in ("//evil.example/x", "/\\evil.example", "https://evil.example/", "javascript:alert(1)"):
        resp = do_verify(client, plain, redirect=evil)
        assert resp.json()["data"]["redirect"] == "/portal", evil       # 只接受以单个 / 开头的站内路径


def test_verify_rejects_invalid_input(client, make_app, make_rule, make_code) -> None:
    login_session(client, make_app, make_rule, make_code)

    unknown = do_verify(client, generate("UAMP"))                       # 未签发过的授权码
    assert unknown.status_code == 401 and unknown.json()["code"] == 20001

    _pending, pending_plain = make_code(status=0)
    resp = do_verify(client, pending_plain)
    assert resp.status_code == 403 and resp.json()["code"] == 20005     # 待启用

    _disabled, disabled_plain = make_code(status=2)
    resp = do_verify(client, disabled_plain)
    assert resp.status_code == 403 and resp.json()["code"] == 20002     # 已禁用

    missing = client.post(VERIFY_URL, {}, format="json", HTTP_ORIGIN=ORIGIN)
    assert missing.status_code == 400 and missing.json()["code"] == 10001
    assert {item["field"] for item in missing.json()["data"]["errors"]} == {"code"}
    # 注：缺 Origin 的表现属于后台守卫中间件（公共层），验证接口自身不重复校验，这里不断言。


def test_verify_replaces_previous_session(client, make_app, make_rule, make_code) -> None:
    _code, plain, _data = login_session(client, make_app, make_rule, make_code)
    first_token = client.cookies.get("uamp_session").value
    first_count = AuthSession.objects.count()

    second = do_verify(client, plain)                                   # 同一浏览器重新验证（AUTH-025）
    assert second.status_code == 200
    second_token = client.cookies.get("uamp_session").value
    assert second_token != first_token                                  # 每次验证签发全新令牌

    rows = list(AuthSession.objects.order_by("id"))
    assert len(rows) == first_count + 1
    old_row = rows[first_count - 1]
    assert (old_row.status, old_row.end_reason) == ("ended", "LOGOUT")  # 旧会话随之结束
    assert rows[-1].status == "active"

    stale = APIClient()
    stale.cookies["uamp_session"] = first_token                         # 把旧 Cookie 塞回请求
    resp = stale.get(SESSION_URL)
    assert resp.status_code == 401 and resp.json()["code"] == 20011     # 旧令牌已失效


# ------------------------------------------------------------------ 会话与续期
def test_session_and_renew_require_cookie(client) -> None:
    resp = client.get(SESSION_URL)
    assert resp.status_code == 401 and resp.json()["code"] == 20011     # 无会话 20011
    resp = client.post(RENEW_URL, format="json")
    assert resp.status_code == 401 and resp.json()["code"] == 20011


def test_session_and_renew_roundtrip(client, make_app, make_rule, make_code) -> None:
    code, _plain, data = login_session(client, make_app, make_rule, make_code)

    detail = client.get(SESSION_URL).json()["data"]
    assert detail["expires_at"] >= data["session"]["expires_at"]        # 请求本身算活动，过期时间只会顺延

    renewed = client.post(RENEW_URL, format="json").json()["data"]
    assert renewed["duration_minutes"] == code.session_duration_minutes
    assert renewed["expires_at"] >= detail["expires_at"]                # 心跳使过期时间顺延（AUTH-022）


def test_renew_disabled_returns_stored_value(client, make_app, make_rule, make_code) -> None:
    _code, _plain, data = login_session(client, make_app, make_rule, make_code)
    stored = data["session"]["expires_at"]                              # AUTH-034：关闭自动续期

    with mock.patch("apps.permission.services.session.get_config", return_value=False):
        renewed = client.post(RENEW_URL, format="json").json()["data"]
    assert renewed["expires_at"] == stored                              # 原样返回过期时间


# ------------------------------------------------------------------ 退出
def test_logout_ends_session_and_clears_cookie(client, make_app, make_rule, make_code) -> None:
    _code, _plain, _data = login_session(client, make_app, make_rule, make_code)

    resp = client.post(LOGOUT_URL, format="json", HTTP_ORIGIN=ORIGIN)
    assert resp.json() == {"code": 0, "message": "ok", "data": None}
    assert client.cookies.get("uamp_session").value == ""               # 清除浏览器 Cookie（AUTH-024）

    row = AuthSession.objects.get()
    assert (row.status, row.end_reason) == ("ended", "LOGOUT")          # Redis 键删除，记录置为 ended

    after = client.get(SESSION_URL)                                     # 退出后的访问按未登录处理
    assert after.status_code == 401 and after.json()["code"] == 20011


def test_logout_without_session_succeeds(client) -> None:
    resp = client.post(LOGOUT_URL, format="json", HTTP_ORIGIN=ORIGIN)   # 匿名接口：没有会话也返回成功
    assert resp.json() == {"code": 0, "message": "ok", "data": None}


# ------------------------------------------------------------------ 门户菜单
def test_apps_menu_contains_only_authorized_active_apps(client, make_app, make_rule, make_code) -> None:
    assigned = make_app(code="DATA_SYS", name="数据管理系统", description="业务数据")
    make_rule(assigned, "/data")
    unassigned = make_app(code="TASK_SYS", name="任务管理")
    make_rule(unassigned, "/task")
    disabled = make_app(code="STOPPED_SYS", is_active=False)
    make_rule(disabled, "/stopped")
    _code, plain = make_code(apps=[assigned, disabled])

    resp = do_verify(client, plain)
    assert resp.status_code == 200
    data = client.get(APPS_URL).json()["data"]                          # APP-008：菜单由服务端生成

    codes = [item["code"] for group in data["groups"] for item in group["apps"]]
    assert codes == ["DATA_SYS"]                                        # 未授权与已停用的应用不出现在菜单
    group = data["groups"][0]
    assert {"code", "name", "icon", "apps"} == set(group)
    item = group["apps"][0]
    assert item["url"] == "/data/"                                      # 主规则路径加末尾斜杠
    assert item["description"] == "业务数据" and item["name"] == "数据管理系统"
