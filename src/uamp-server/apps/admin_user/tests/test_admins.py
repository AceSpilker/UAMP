"""管理员管理接口：新增与冲突、密码策略、编辑与角色分配（整体替换、可再次分配）、启停保护、重置密码。"""
import pytest

from apps.admin_user.models import Admin, AdminRole
from common.exceptions.errors import DATA_CONFLICT
from conftest import PASSWORD, api_url, login

pytestmark = pytest.mark.django_db

ADMINS_URL = api_url("admins/")
TEST_ORIGIN = "http://testserver"


def create_payload(**overrides) -> dict:
    base = {"username": "ops.manager", "password": PASSWORD, "display_name": "运维经理", "role_ids": [], "email": "",
            "phone": ""}
    base.update(overrides)
    return base


def fields_of(resp) -> dict:
    body = resp.json()
    assert resp.status_code == 400 and body["code"] == 10001, body
    return {item["field"]: item["message"] for item in body["data"]["errors"]}


def test_create_admin_with_roles(admin_client, make_role) -> None:
    role = make_role(permissions=("app:*",))
    resp = admin_client.post(
        ADMINS_URL, create_payload(role_ids=[role.pk], email="ops@example.com", phone="13800000000"), format="json",
    )
    assert resp.status_code == 200, resp.content
    data = resp.json()["data"]
    assert data["username"] == "ops.manager" and data["display_name"] == "运维经理"
    assert data["roles"] == [{"id": role.pk, "code": role.code, "name": role.name}]
    assert data["email"] == "ops@example.com" and data["phone"] == "13800000000"
    assert data["is_active"] is True and data["is_superuser"] is False
    assert data["is_self"] is False
    assert data["last_login_at"] is None and data["last_login_ip"] == ""

    detail = admin_client.get(f"{ADMINS_URL}{data['id']}/").json()["data"]
    assert detail == data


def test_create_conflicts_case_insensitive(admin_client, make_role) -> None:
    role = make_role()
    assert admin_client.post(ADMINS_URL, create_payload(role_ids=[role.pk]), format="json").status_code == 200

    again = admin_client.post(ADMINS_URL, create_payload(username="OPS.MANAGER", role_ids=[role.pk]), format="json")
    assert again.status_code == 409 and again.json()["code"] == DATA_CONFLICT     # 用户名不区分大小写
    assert "已存在" in again.json()["data"]["detail"]


def test_create_password_and_username_rules(admin_client) -> None:
    for weak in ("short1A", "nodigitshere", "123456789012", "has space123"):
        resp = admin_client.post(ADMINS_URL, create_payload(password=weak), format="json")
        assert "password" in fields_of(resp), weak                     # 密码至少 10 位且含字母与数字（ADMIN-003）

    resp = admin_client.post(ADMINS_URL, create_payload(username="ab"), format="json")
    assert "username" in fields_of(resp)                               # 3 到 64 位
    resp = admin_client.post(ADMINS_URL, create_payload(username="带空格的名字"), format="json")
    assert "username" in fields_of(resp)

    resp = admin_client.post(ADMINS_URL, create_payload(role_ids=[999]), format="json")
    assert "role_ids" in fields_of(resp)                               # 角色必须存在

    resp = admin_client.post(ADMINS_URL, {"username": "nouser", "password": PASSWORD}, format="json")
    assert "display_name" in fields_of(resp)                           # 显示名称必填


def test_list_filters(admin_client, admin, make_admin) -> None:
    make_admin(username="wang.wu", display_name="王五")
    make_admin(username="zhao.liu", display_name="赵六", is_active=False)

    data = admin_client.get(ADMINS_URL).json()["data"]
    assert set(data) == {"list", "total", "page", "page_size"}         # 分页结构
    actor = next(item for item in data["list"] if item["id"] == admin.pk)
    assert actor["is_self"] is True                                    # 自己的记录带 is_self

    search = admin_client.get(f"{ADMINS_URL}?keyword=王五").json()["data"]
    assert search["total"] == 1 and search["list"][0]["display_name"] == "王五"
    search = admin_client.get(f"{ADMINS_URL}?keyword=WANG").json()["data"]
    assert search["total"] == 1 and search["list"][0]["username"] == "wang.wu"      # 用户名模糊、不区分大小写

    inactive = admin_client.get(f"{ADMINS_URL}?is_active=false").json()["data"]
    assert inactive["total"] == 1 and inactive["list"][0]["username"] == "zhao.liu"


def test_update_replaces_roles_and_allows_reassign(admin_client, make_admin, make_role) -> None:
    member = make_admin(permissions=())                                # 不带角色
    role_a = make_role(permissions=("app:*",))
    role_b = make_role(permissions=("auth:code:list",))

    def put(role_ids) -> dict:
        resp = admin_client.put(f"{ADMINS_URL}{member.pk}/",
                                {"display_name": member.display_name, "role_ids": role_ids}, format="json")
        assert resp.status_code == 200, resp.content
        return resp.json()["data"]

    assert put([role_a.pk])["roles"] == [{"id": role_a.pk, "code": role_a.code, "name": role_a.name}]
    assert put([role_b.pk])["roles"][0]["id"] == role_b.pk
    again = put([role_a.pk])                                           # 重新分配之前移除过的角色
    assert again["roles"][0]["id"] == role_a.pk
    live = AdminRole.objects.filter(admin=member, role=role_a)
    assert live.count() == 1                                           # deleted_id 释放了唯一键，不产生重复
    assert AdminRole.all_objects.filter(admin=member).count() == 3     # 历史关联都还在（打标记不删行）

    contact = admin_client.put(f"{ADMINS_URL}{member.pk}/",
                               {"display_name": "新名字", "role_ids": [], "email": "new@example.com", "phone": "139"},
                               format="json").json()["data"]
    assert contact["display_name"] == "新名字" and contact["email"] == "new@example.com" and contact["phone"] == "139"
    assert contact["roles"] == []


def test_cannot_disable_self(admin, admin_client) -> None:
    resp = admin_client.post(f"{ADMINS_URL}{admin.pk}/disable/", format="json")
    assert resp.status_code == 409 and resp.json()["code"] == DATA_CONFLICT        # 不能对自己操作（ADMIN-008）
    resp = admin_client.post(f"{ADMINS_URL}{admin.pk}/enable/", format="json")
    assert resp.status_code == 409 and resp.json()["code"] == DATA_CONFLICT


def test_last_active_superuser_protected(admin_client, superadmin) -> None:
    resp = admin_client.post(f"{ADMINS_URL}{superadmin.pk}/disable/", format="json")
    assert resp.status_code == 409 and resp.json()["code"] == DATA_CONFLICT
    detail = resp.json()["data"]["detail"]
    assert "超级管理员" in detail                                       # 最后一名启用的超级管理员（ADMIN-008）

    Admin.objects.create_superuser(username="root.two", password=PASSWORD, display_name="二号超管")
    resp = admin_client.post(f"{ADMINS_URL}{superadmin.pk}/disable/", format="json")
    assert resp.status_code == 200 and resp.json()["data"]["is_active"] is False


def login_response(username: str, password: str):
    from rest_framework.test import APIClient

    return APIClient().post("/api/v1/admin/auth/login/", {"username": username, "password": password}, format="json",
                            HTTP_ORIGIN=TEST_ORIGIN)


def test_disable_ends_sessions(admin_client, make_admin) -> None:
    target = make_admin()
    target_client = login(target.username)

    resp = admin_client.post(f"{ADMINS_URL}{target.pk}/disable/", format="json")
    assert resp.status_code == 200 and resp.json()["data"]["is_active"] is False

    after = target_client.get("/api/v1/admin/auth/me/")                # 会话立即失效（ADMIN-007）
    assert after.status_code == 401 and after.json()["code"] == 40004

    denied = login_response(target.username, PASSWORD)                 # 已禁用不能再登录
    assert denied.status_code == 403 and denied.json()["code"] == 40003

    resp = admin_client.post(f"{ADMINS_URL}{target.pk}/enable/", format="json")
    assert resp.status_code == 200 and resp.json()["data"]["is_active"] is True
    assert login_response(target.username, PASSWORD).status_code == 200             # 启用后可以重新登录


def test_reset_password(admin_client, make_admin) -> None:
    target = make_admin()
    target_client = login(target.username)

    weak = admin_client.post(f"{ADMINS_URL}{target.pk}/reset-password/", {"new_password": "short1A"}, format="json")
    assert "new_password" in fields_of(weak)

    reset = {"new_password": "Freshpass123"}
    resp = admin_client.post(f"{ADMINS_URL}{target.pk}/reset-password/", reset, format="json")
    assert resp.json() == {"code": 0, "message": "ok", "data": None}

    assert target_client.get("/api/v1/admin/auth/me/").status_code == 401          # 该管理员的会话全部失效
    assert login_response(target.username, PASSWORD).json()["code"] == 40001       # 旧密码失效
    assert login_response(target.username, "Freshpass123").status_code == 200


def test_no_delete(admin_client, admin) -> None:
    # 管理员不提供删除（ADMIN-008）。视图未声明 destroy，RolePermission 对"未声明且非只读"的动作
    # 在 dispatch 阶段一律 403（10006），到不了 DRF 的"方法不允许"，这是平台的统一语义。
    resp = admin_client.delete(f"{ADMINS_URL}{admin.pk}/")
    assert resp.status_code == 403 and resp.json()["code"] == 10006
