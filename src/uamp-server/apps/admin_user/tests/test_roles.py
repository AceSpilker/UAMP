"""角色管理接口：权限点校验（含通配）、内置角色保护、删除条件、权限目录、权限变更下一次请求生效。"""
import pytest

from apps.admin_user.models import AdminRole
from conftest import api_url, login

pytestmark = pytest.mark.django_db

ROLES_URL = api_url("roles/")
ADMINS_URL = api_url("admins/")


def role_payload(**overrides) -> dict:
    base = {"code": "OPS_TEAM", "name": "运维管理员", "description": "负责发布与巡检",
            "permissions": ["nginx:config:publish", "monitor:*"], "sort": 30}
    base.update(overrides)
    return base


def test_list_not_paginated_with_admin_count(admin, admin_client, make_role) -> None:
    role = admin.role_links.first().role                              # make_admin 给管理员建的角色
    resp = admin_client.get(ROLES_URL)
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert isinstance(data, list)                                     # 不分页：data 是数组
    item = next(entry for entry in data if entry["id"] == role.pk)
    assert item["admin_count"] == 1                                   # 拥有这个角色的管理员人数
    assert item["permissions"] == ["*"] and item["is_builtin"] is False
    assert {"id", "code", "name", "description", "permissions", "is_builtin", "sort", "admin_count", "created_at",
            "updated_at"} == set(item)


def test_create_role(admin_client) -> None:
    resp = admin_client.post(ROLES_URL, role_payload(), format="json")
    assert resp.status_code == 200, resp.content
    data = resp.json()["data"]
    assert data["code"] == "OPS_TEAM" and data["name"] == "运维管理员"
    assert data["permissions"] == ["nginx:config:publish", "monitor:*"]   # 原样保存，匹配时再解释通配
    assert data["is_builtin"] is False and data["sort"] == 30


def test_create_validations(admin_client, make_role) -> None:
    existing = make_role()

    def post(**overrides):
        resp = admin_client.post(ROLES_URL, role_payload(**overrides), format="json")
        body = resp.json()
        assert resp.status_code == 400 and body["code"] == 10001, body
        return {item["field"] for item in body["data"]["errors"]}

    assert "permissions" in post(permissions=["foo:bar:baz"])         # 权限点必须在目录内
    assert "permissions" in post(permissions=["app:nope:*"])
    assert "permissions" in post(permissions="app:*")                 # 必须是数组
    assert "code" in post(code="A-B")                                 # 编码只含大写字母、数字与下划线
    normalized = admin_client.post(ROLES_URL, role_payload(code="lower_team"), format="json")
    assert normalized.status_code == 200 and normalized.json()["data"]["code"] == "LOWER_TEAM"
    assert "code" in post(code="1ABC")
    assert "code" in post(code="A")
    assert "code" in post(code="SUPER_ADMIN")                         # 内置角色编码保留

    conflict = admin_client.post(ROLES_URL, role_payload(code=existing.code), format="json")
    assert conflict.status_code == 409 and conflict.json()["code"] == 10003   # 编码唯一，删除后仍然占用


def test_wildcard_forms_are_accepted(admin_client) -> None:
    resp = admin_client.post(ROLES_URL, role_payload(code="WILD_ALL", permissions=["*"]), format="json")
    assert resp.status_code == 200
    resp = admin_client.post(ROLES_URL, role_payload(code="WILD_MODULE", permissions=["app:*"]), format="json")
    assert resp.status_code == 200
    resp = admin_client.post(ROLES_URL, role_payload(code="WILD_RESOURCE", permissions=["proxy:rule:*"]), format="json")
    assert resp.status_code == 200                                    # 三种通配形式（PERM-004）


def test_builtin_role_protection(admin_client, make_role) -> None:
    super_role = make_role(code="SUPER_ADMIN", is_builtin=True, permissions=["*"])
    admin_role = make_role(code="ADMIN", is_builtin=True, permissions=["app:*"])

    rename = {"name": "改名", "permissions": [], "sort": 0}
    resp = admin_client.put(f"{ROLES_URL}{super_role.pk}/", rename, format="json")
    assert resp.status_code == 409 and resp.json()["code"] == 10003   # SUPER_ADMIN 不可修改（PERM-006）
    resp = admin_client.delete(f"{ROLES_URL}{super_role.pk}/")
    assert resp.status_code == 409 and resp.json()["code"] == 10003   # 也不可删除

    resp = admin_client.delete(f"{ROLES_URL}{admin_role.pk}/")
    assert resp.status_code == 409 and resp.json()["code"] == 10003   # 内置角色不可删除
    adjust = {"name": admin_role.name, "permissions": ["app:application:list"], "sort": 0}
    resp = admin_client.put(f"{ROLES_URL}{admin_role.pk}/", adjust, format="json")
    assert resp.status_code == 200 and resp.json()["data"]["permissions"] == ["app:application:list"]   # 权限可调整


def test_delete_conditions(admin_client, admin, make_role) -> None:
    role = make_role(permissions=("app:*",))
    AdminRole.objects.create(admin=admin, role=role)                  # 角色还有管理员在用

    resp = admin_client.delete(f"{ROLES_URL}{role.pk}/")
    assert resp.status_code == 409 and resp.json()["code"] == 10003
    assert "1 名管理员" in resp.json()["data"]["detail"]              # 提示仍然使用的人数

    AdminRole.objects.filter(admin=admin, role=role).delete()         # 解除分配（打删除标记）
    resp = admin_client.delete(f"{ROLES_URL}{role.pk}/")
    assert resp.json() == {"code": 0, "message": "ok", "data": None}  # 逻辑删除

    assert admin_client.get(f"{ROLES_URL}{role.pk}/").status_code == 404
    listing = admin_client.get(ROLES_URL).json()["data"]
    assert role.pk not in {item["id"] for item in listing}
    links = AdminRole.all_objects.filter(role=role)
    assert links.count() == 1 and links.first().is_deleted            # 与管理员的关联一并打删除标记


def test_permissions_catalog(admin_client) -> None:
    data = admin_client.get(f"{ROLES_URL}permissions/").json()["data"]
    modules = {module["module"]: module for module in data["modules"]}
    assert {"app", "auth", "proxy", "nginx", "monitor", "system", "audit"} <= set(modules)
    application = modules["app"]["resources"]
    target = next(resource for resource in application if resource["resource"] == "application")
    assert {"code": "app:application:list", "action": "list", "label": "查看列表"} in target["actions"]


def test_permission_change_takes_effect_on_next_request(make_admin, make_role, admin_client) -> None:
    role = make_role(permissions=["system:admin:list"])
    member = make_admin(permissions=())
    AdminRole.objects.create(admin=member, role=role)
    member_client = login(member.username)

    assert member_client.get(ADMINS_URL).status_code == 200           # 有权限时放行

    resp = admin_client.put(f"{ROLES_URL}{role.pk}/", {"name": role.name, "permissions": [], "sort": 0}, format="json")
    assert resp.status_code == 200
    denied = member_client.get(ADMINS_URL)                            # 不需要重新登录（PERM-005）
    assert denied.status_code == 403 and denied.json()["code"] == 10006

    restore = {"name": role.name, "permissions": ["system:admin:list"], "sort": 0}
    resp = admin_client.put(f"{ROLES_URL}{role.pk}/", restore, format="json")
    assert resp.status_code == 200
    assert member_client.get(ADMINS_URL).status_code == 200           # 加回后下一次请求恢复


def test_wildcard_covers_resource_actions(make_admin, make_role) -> None:
    """通配权限：system:admin:* 覆盖管理员资源的全部动作，不覆盖角色（PERM-004）。"""
    role = make_role(permissions=["system:admin:*"])
    member = make_admin(permissions=())
    AdminRole.objects.create(admin=member, role=role)
    member_client = login(member.username)

    assert member_client.get(ADMINS_URL).status_code == 200
    resp = member_client.post(ADMINS_URL, {"username": "wild.covered", "password": "Wildcover123",
                                           "display_name": "通配", "role_ids": []}, format="json")
    assert resp.status_code == 200, resp.content                     # create 也被通配覆盖

    resp = member_client.post(ROLES_URL, {"code": "NO_WAY", "name": "越权", "permissions": []}, format="json")
    assert resp.status_code == 403 and resp.json()["code"] == 10006  # 但不覆盖其他资源
