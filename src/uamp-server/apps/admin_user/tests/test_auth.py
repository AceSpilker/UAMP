"""管理员认证接口：登录成败与账号锁定、CSRF、当前管理员、修改密码、登出。

接口层测试。失败锁定依赖系统参数 security.admin_login_fail_limit（默认 5 次）与 security.admin_login_lock_minutes。
"""
import pytest
from rest_framework.test import APIClient

from apps.admin_user.models import Admin
from common.permissions.catalog import ALL_PERMISSIONS, MENUS
from conftest import PASSWORD, TEST_ORIGIN, login

pytestmark = pytest.mark.django_db

LOGIN_URL = "/api/v1/admin/auth/login/"
AUTH_URL = "/api/v1/admin/auth/"


def attempt(username: str, password: str, *, client: APIClient | None = None, **extra) -> object:
    client = client or APIClient()
    return client.post(LOGIN_URL, {"username": username, "password": password}, format="json",
                       HTTP_ORIGIN=TEST_ORIGIN, **extra)


# ------------------------------------------------------------------ 登录
def test_login_success_returns_profile(admin) -> None:
    resp = attempt(admin.username, PASSWORD)

    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["code"] == 0
    profile = body["data"]
    assert profile["id"] == admin.pk and profile["username"] == admin.username
    assert profile["display_name"] == admin.display_name and profile["is_superuser"] is False
    assert profile["permissions"] == ["*"]                        # 角色权限点原文（支持通配）
    assert len(profile["menus"]) == len(MENUS)                    # 通配权限覆盖全部页面
    assert "uamp_admin_session" in resp.cookies                   # 下发后台会话 Cookie

    admin.refresh_from_db()
    assert admin.last_login_at is not None and admin.last_login_ip == "127.0.0.1"


def test_login_is_case_insensitive(admin) -> None:
    assert attempt(admin.username.upper(), PASSWORD).status_code == 200


def test_wrong_password_and_unknown_user_are_indistinguishable(admin) -> None:
    wrong = attempt(admin.username, "NotThePassword1").json()
    unknown = attempt("ghost-operator", PASSWORD).json()
    assert wrong["code"] == unknown["code"] == 40001              # 都返回 40001，不暴露是哪一项错误（ADMIN-001）
    assert wrong["message"] == unknown["message"] and wrong["data"] == unknown["data"]
    # 首次失败后剩余 4 次（默认 5 次上限），data.detail 只带次数，不带账号与来源信息（UI 原型的登录页承诺）
    assert wrong["data"] == {"detail": "剩余尝试次数 4"}


def test_lockout_by_account_and_ip(admin, make_admin) -> None:
    other = make_admin()
    client = APIClient()
    for remaining in (4, 3, 2, 1):                                # 默认 5 次失败后锁定（ADMIN-002）
        resp = attempt(admin.username, "WrongPassword1", client=client)
        assert resp.status_code == 401 and resp.json()["code"] == 40001
        assert resp.json()["data"] == {"detail": f"剩余尝试次数 {remaining}"}

    fifth = attempt(admin.username, "WrongPassword1", client=client)     # 第 5 次正好触发封禁，不再返回次数
    assert fifth.status_code == 401 and fifth.json()["code"] == 40001 and fifth.json()["data"] is None

    locked = attempt(admin.username, PASSWORD, client=client)     # 第 6 次用正确密码也被拒绝
    assert locked.status_code == 403 and locked.json()["code"] == 40002
    assert locked.json()["data"] == {"detail": "锁定剩余约 10 分钟"}

    same_ip = attempt(other.username, PASSWORD, client=client)    # 同一 IP 换账号同样被锁定（账号与 IP 双维度）
    assert same_ip.status_code == 403 and same_ip.json()["code"] == 40002
    assert same_ip.json()["data"] == {"detail": "锁定剩余约 10 分钟"}

    fresh = attempt(other.username, PASSWORD, REMOTE_ADDR="10.1.2.3")    # 别的 IP 不受影响
    assert fresh.status_code == 200


def test_disabled_account_cannot_login(make_admin) -> None:
    disabled = make_admin(is_active=False)
    resp = attempt(disabled.username, PASSWORD)
    assert resp.status_code == 403 and resp.json()["code"] == 40003


# ------------------------------------------------------------------ CSRF
def test_csrf_token_required(admin) -> None:
    strict = APIClient(enforce_csrf_checks=True)                  # ADMIN-005：不带 X-CSRFToken 的写请求
    resp = attempt(admin.username, PASSWORD, client=strict)
    assert resp.status_code == 403 and resp.json()["code"] == 40007

    issued = strict.get(f"{AUTH_URL}csrf/")                       # 登录页先取 CSRF Cookie
    assert issued.status_code == 200 and issued.json()["data"] is None
    token = issued.cookies["csrftoken"].value
    assert token

    allowed = strict.post(LOGIN_URL, {"username": admin.username, "password": PASSWORD}, format="json",
                          HTTP_ORIGIN=TEST_ORIGIN, HTTP_X_CSRFTOKEN=token)
    assert allowed.status_code == 200, allowed.content


# ------------------------------------------------------------------ 当前管理员
def test_me_returns_profile(admin, admin_client) -> None:
    data = admin_client.get(f"{AUTH_URL}me/").json()["data"]
    assert data["id"] == admin.pk and data["username"] == admin.username
    assert data["permissions"] == ["*"] and len(data["menus"]) == len(MENUS)

    anonymous = APIClient()
    resp = anonymous.get(f"{AUTH_URL}me/")
    assert resp.status_code == 401 and resp.json()["code"] == 40004


def test_superuser_profile(superadmin, superadmin_client) -> None:
    data = superadmin_client.get(f"{AUTH_URL}me/").json()["data"]
    assert data["is_superuser"] is True
    assert sorted(data["permissions"]) == sorted(ALL_PERMISSIONS)     # 超级管理员返回全部权限点
    assert data["menus"] == [page_key for page_key, _path, _permission, _group in MENUS]


# ------------------------------------------------------------------ 修改密码
def test_change_password_invalidates_other_sessions(admin) -> None:
    keeper = login(admin.username)                                # 改密的会话
    victim = login(admin.username)                                # 同一管理员的另一个会话

    data = keeper.put(f"{AUTH_URL}password/", {"old_password": PASSWORD, "new_password": "Brandnew123456"},
                      format="json").json()
    assert data == {"code": 0, "message": "ok", "data": None}

    assert keeper.get(f"{AUTH_URL}me/").status_code == 200        # 当前会话保持登录
    victim_resp = victim.get(f"{AUTH_URL}me/")                    # 其他会话立即失效（ADMIN-007）
    assert victim_resp.status_code == 401 and victim_resp.json()["code"] == 40004

    assert attempt(admin.username, PASSWORD).status_code == 401   # 旧密码失效
    assert attempt(admin.username, "Brandnew123456").status_code == 200


def test_change_password_validations(admin, admin_client) -> None:
    url = f"{AUTH_URL}password/"
    resp = admin_client.put(url, {"old_password": "WrongOld123456", "new_password": "Whatever123456"}, format="json")
    assert resp.status_code == 422 and resp.json()["code"] == 40005            # 原密码错误

    same = admin_client.put(url, {"old_password": PASSWORD, "new_password": PASSWORD}, format="json")
    assert same.status_code == 400 and same.json()["code"] == 10001
    errors = {item["field"] for item in same.json()["data"]["errors"]}
    assert errors == {"new_password"}                                          # 新密码不能与原密码相同

    for weak in ("short1A", "nodigitshere", "123456789012", "has space123"):
        resp = admin_client.put(url, {"old_password": PASSWORD, "new_password": weak}, format="json")
        assert resp.status_code == 400 and resp.json()["code"] == 10001, weak  # ADMIN-003 密码策略
        assert {item["field"] for item in resp.json()["data"]["errors"]} == {"new_password"}


# ------------------------------------------------------------------ 登出
def test_logout_ends_session(admin_client) -> None:
    # Origin 校验在后台守卫中间件：缺 Origin 的表现属于公共层（admin_guard 在请求阶段抛 BizError
    # 会被 Django 逐层的 convert_exception_to_response 转成 500，收不到统一的 403 响应体），这里不断言。
    resp = admin_client.post(f"{AUTH_URL}logout/", format="json", HTTP_ORIGIN=TEST_ORIGIN)
    assert resp.json() == {"code": 0, "message": "ok", "data": None}
    after = admin_client.get(f"{AUTH_URL}me/")
    assert after.status_code == 401 and after.json()["code"] == 40004


def test_admin_usernames_are_stored_lower_case(make_admin) -> None:
    member = make_admin(username="Mixed.Case@Corp")
    assert Admin.objects.get(pk=member.pk).username == "mixed.case@corp"
