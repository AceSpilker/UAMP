"""内部鉴权接口：verify 的四步核对与响应头、unauthenticated / forbidden 的页面导航与接口请求两种表现、
来源校验（不在 Nginx 网段或缺少 X-Original-URI 一律 404）。

开发配置的 NGINX_INTERNAL_CIDRS 是 127.0.0.0/8，测试客户端的 REMOTE_ADDR 默认就是 127.0.0.1；
用 REMOTE_ADDR=… 显式模拟外部来源。
"""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.authorization.services import invalidate_authz_cache
from apps.permission.models import AuthSession
from apps.permission.services import SessionStore

from .conftest import IP, UA

pytestmark = pytest.mark.django_db

VERIFY_URL = "/api/v1/internal/auth/verify"
UNAUTH_URL = "/api/v1/internal/auth/unauthenticated"
FORBIDDEN_URL = "/api/v1/internal/auth/forbidden"

EXTERNAL_ADDR = "203.0.113.9"                        # 不在 NGINX_INTERNAL_CIDRS 内的来源


def internal_get(client, url: str, *, uri: str = "/data/list", token: str = "", **extra):
    headers = {"HTTP_X_ORIGINAL_URI": uri, **extra}
    if token:
        headers["HTTP_COOKIE"] = f"uamp_session={token}"
    return client.get(url, **headers)


def build_session(make_app, make_rule, make_code, *, app_active=True) -> tuple:
    """一个已启用应用（/data）、一张授权给它的授权码和它的一个在线会话。返回 (app, code, session, token)。"""
    app = make_app(code="DATA_SYS", name="数据管理系统", is_active=app_active)
    make_rule(app, "/data")
    code, _plain = make_code(apps=[app])
    session, token = SessionStore.create(code, IP, UA)
    return app, code, session, token


# ------------------------------------------------------------------ verify
def test_verify_requires_internal_source(client) -> None:
    resp = client.get(VERIFY_URL, REMOTE_ADDR=EXTERNAL_ADDR, HTTP_X_ORIGINAL_URI="/data/list")   # GATE-011
    assert resp.status_code == 404
    resp = client.get(VERIFY_URL)                         # 合法来源（127.0.0.1）但缺少 X-Original-URI
    assert resp.status_code == 404


def test_verify_without_session_returns_401(client) -> None:
    resp = internal_get(client, VERIFY_URL)
    assert resp.status_code == 401
    assert resp.content == b""                                                    # 不带响应体（GATE-001）


def test_verify_allows_authorized_session(client, make_app, make_rule, make_code) -> None:
    app, code, session, token = build_session(make_app, make_rule, make_code)

    resp = internal_get(client, VERIFY_URL, token=token, uri="/data/echo")
    assert resp.status_code == 200                                                # GATE-002
    assert resp.headers["X-Uamp-Session"] == str(session.id)                      # 写入访问日志，用于关联会话
    assert resp.headers["X-Uamp-Code"] == str(code.pk)
    assert resp.headers["X-Uamp-App"] == app.code

    deep = internal_get(client, VERIFY_URL, token=token, uri="/data/list?page=2&kw=a")
    assert deep.status_code == 200                                                # 查询串不影响按路径匹配规则


def test_verify_denies_unassigned_app(client, make_app, make_rule, make_code) -> None:
    _app, _code, _session, token = build_session(make_app, make_rule, make_code)
    other = make_app(code="TASK_SYS")
    make_rule(other, "/task")

    assert internal_get(client, VERIFY_URL, token=token, uri="/task/x").status_code == 403         # GATE-003

    forbidden = internal_get(client, FORBIDDEN_URL, token=token, uri="/task/x", HTTP_ACCEPT="application/json")
    assert forbidden.status_code == 403
    assert forbidden.json() == {"code": 20012, "message": "无权访问该应用", "data": None}           # 不在授权范围

    redirected = internal_get(client, FORBIDDEN_URL, token=token, uri="/task/x", HTTP_SEC_FETCH_DEST="document")
    assert redirected.status_code == 302
    assert redirected.headers["Location"] == "/portal?forbidden=%2Ftask%2Fx"


def test_verify_denies_disabled_app(client, make_app, make_rule, make_code) -> None:
    _app, _code, _session, token = build_session(make_app, make_rule, make_code, app_active=False)

    assert internal_get(client, VERIFY_URL, token=token, uri="/data/x").status_code == 403         # GATE-004

    forbidden = internal_get(client, FORBIDDEN_URL, token=token, uri="/data/x", HTTP_ACCEPT="application/json")
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == 20013                                      # 应用已停用


def test_verify_401_when_code_disabled_revokes_session(client, make_app, make_rule, make_code) -> None:
    _app, code, session, token = build_session(make_app, make_rule, make_code)

    code.status = 2
    code.save(update_fields=["status"])
    invalidate_authz_cache(code.pk)                                               # 禁用后授权范围缓存立即失效

    resp = internal_get(client, VERIFY_URL, token=token, uri="/data/x")
    assert resp.status_code == 401                                                # AUTH-026
    row = AuthSession.objects.get(pk=session.id)
    assert (row.status, row.end_reason) == ("revoked", "CODE_DISABLED")           # 授权码失效即结束会话

    after = internal_get(client, UNAUTH_URL, token=token, HTTP_ACCEPT="application/json")
    assert after.status_code == 401 and after.json()["code"] == 20011


def test_verify_401_when_session_expired(client, make_app, make_rule, make_code) -> None:
    _app, _code, session, token = build_session(make_app, make_rule, make_code)
    AuthSession.objects.filter(pk=session.id).update(expires_at=timezone.now() - timedelta(seconds=1))

    resp = internal_get(client, VERIFY_URL, token=token, uri="/data/x")
    assert resp.status_code == 401                                            # 空闲超时（AUTH-020）


# ------------------------------------------------------------------ unauthenticated
def test_unauthenticated_redirects_page_navigation(client) -> None:
    resp = internal_get(client, UNAUTH_URL, uri="/data/list?page=2", HTTP_SEC_FETCH_DEST="document")
    assert resp.status_code == 302
    assert resp.headers["Location"] == "/?redirect=%2Fdata%2Flist%3Fpage%3D2"     # 完整编码，验证后准确回跳

    legacy = internal_get(client, UNAUTH_URL, uri="/data/list", HTTP_ACCEPT="text/html")
    assert legacy.status_code == 302                                              # 没有 Sec-Fetch-Dest 时按 Accept 兜底

    json_like = internal_get(client, UNAUTH_URL, uri="/data/list", HTTP_ACCEPT="application/json, text/html")
    assert json_like.status_code == 401                                           # 接口请求不跳转


def test_unauthenticated_returns_json_for_api_requests(client) -> None:
    resp = internal_get(client, UNAUTH_URL, HTTP_ACCEPT="application/json")
    assert resp.status_code == 401
    body = resp.json()
    assert body["code"] == 20011 and body["data"] == {"redirect": "/"}
    assert resp.cookies["uamp_session"].value == ""                               # 顺便清掉已失效的 Cookie


def test_unauthenticated_requires_internal_source(client) -> None:
    resp = client.get(UNAUTH_URL, REMOTE_ADDR=EXTERNAL_ADDR, HTTP_X_ORIGINAL_URI="/data/list")
    assert resp.status_code == 404
    assert client.get(UNAUTH_URL, REMOTE_ADDR=EXTERNAL_ADDR).status_code == 404


# ------------------------------------------------------------------ forbidden
def test_forbidden_without_session_points_to_scope_reason(client) -> None:
    resp = internal_get(client, FORBIDDEN_URL, HTTP_ACCEPT="application/json")
    assert resp.status_code == 403 and resp.json()["code"] == 20012               # 没有会话时按"不在授权范围"提示

    redirected = internal_get(client, FORBIDDEN_URL, HTTP_SEC_FETCH_DEST="document", uri="/analysis/x")
    assert redirected.status_code == 302
    assert redirected.headers["Location"] == "/portal?forbidden=%2Fanalysis%2Fx"


def test_forbidden_requires_internal_source(client) -> None:
    resp = client.get(FORBIDDEN_URL, REMOTE_ADDR=EXTERNAL_ADDR, HTTP_X_ORIGINAL_URI="/data/list")
    assert resp.status_code == 404
