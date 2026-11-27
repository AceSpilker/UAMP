"""门户菜单管理：管理页的树（分组 → 应用）与整体保存。"""
import pytest

from apps.app_group.services import portal_menu_data, save_portal_menu
from common.exceptions.errors import BizError

pytestmark = pytest.mark.django_db


def test_树按排序组织并包含未分组应用(make_group, make_app, make_rule):
    group_a = make_group(code="GRP_A", sort=20)
    group_b = make_group(code="GRP_B", sort=10)
    make_app(code="IN_B", group_id=group_b.pk, sort=2)
    make_app(code="IN_A", group_id=group_a.pk, sort=1)
    make_app(code="ORPHAN", sort=1)                              # 没有分组
    tree = portal_menu_data()
    assert [group["group"].code for group in tree["groups"]] == ["GRP_B", "GRP_A"]
    assert [app.code for app in tree["groups"][0]["apps"]] == ["IN_B"]
    assert [app.code for app in tree["ungrouped"]] == ["ORPHAN"]


def test_保存分组排序与应用属性(make_group, make_app):
    group = make_group()
    app = make_app(code="MENU_APP")
    save_portal_menu({
        "groups": [{"id": group.pk, "sort": 42}],
        "apps": [{"id": app.pk, "sort": 7, "show_in_portal": False, "group_id": group.pk}],
    })
    group.refresh_from_db()
    app.refresh_from_db()
    assert group.sort == 42 and app.sort == 7
    assert app.show_in_portal is False and app.group_id == group.pk


def test_应用移出分组(make_group, make_app):
    group = make_group()
    app = make_app(code="MOVE_APP", group_id=group.pk)
    save_portal_menu({"apps": [{"id": app.pk, "group_id": None}]})
    app.refresh_from_db()
    assert app.group_id is None


def test_只提交部分字段时其余保持不变(make_app):
    app = make_app(code="PART_APP", sort=3, show_in_portal=True)
    save_portal_menu({"apps": [{"id": app.pk, "show_in_portal": False}]})
    app.refresh_from_db()
    assert app.sort == 3 and app.show_in_portal is False


def test_应用行引用的分组不存在返回字段级错误(make_app):
    """批量保存里哪一行引用了不存在的分组，错误要指到那一行（10001 字段级，与编辑应用表单的口径一致）。"""
    app = make_app(code="BAD_APP")
    with pytest.raises(BizError) as excinfo:
        save_portal_menu({"apps": [{"id": app.pk, "group_id": 999999}]})
    assert excinfo.value.code == 10001
    assert excinfo.value.data["errors"] == [{"field": f"apps[{app.pk}].group_id", "message": "分组 #999999 不存在"}]


def test_分组排序包含不存在的分组(make_group):
    make_group()
    with pytest.raises(BizError) as excinfo:
        save_portal_menu({"groups": [{"id": 999999, "sort": 1}]})
    assert excinfo.value.code == 10002


# ---------------------------------------------------------------- 接口
def test_菜单树接口(admin_client, db, make_group, make_app):
    group = make_group(code="API_GRP")
    make_app(code="API_APP", group_id=group.pk)
    resp = admin_client.get("/api/v1/manage/portal-menus/")
    body = resp.json()
    assert body["code"] == 0
    groups = body["data"]["groups"]
    assert groups[0]["code"] == "API_GRP" and groups[0]["is_active"] is True
    assert groups[0]["apps"][0]["code"] == "API_APP"
    assert groups[0]["apps"][0]["show_in_portal"] is True


def test_保存接口(admin_client, db, make_group, make_app):
    group = make_group()
    app = make_app(code="SAVE_APP")
    resp = admin_client.put("/api/v1/manage/portal-menus/", {
        "groups": [{"id": group.pk, "sort": 5}],
        "apps": [{"id": app.pk, "sort": 2, "show_in_portal": False, "group_id": group.pk}],
    }, format="json")
    assert resp.json()["code"] == 0
    app.refresh_from_db()
    assert app.sort == 2 and app.show_in_portal is False and app.group_id == group.pk


def test_保存接口的分组不存在返回字段级错误(admin_client, db, make_app):
    app = make_app(code="NOPE_APP")
    resp = admin_client.put("/api/v1/manage/portal-menus/",
                            {"apps": [{"id": app.pk, "group_id": 999999}]}, format="json")
    body = resp.json()
    assert body["code"] == 10001
    assert body["data"]["errors"][0]["field"] == f"apps[{app.pk}].group_id"
