"""门户菜单：以"当前会话已授权的应用"为数据源生成按分组组织的菜单。

菜单是服务端生成的：启用状态、显示开关、主规则与分组排序都在这里叠加，前端只负责渲染。
"""
import pytest

from apps.application.services.menu import build_portal_menu, portal_apps

pytestmark = pytest.mark.django_db


def codes(menu: list[dict]) -> dict[str, list[str]]:
    return {group["code"]: [app["code"] for app in group["apps"]] for group in menu}


def make_tree(make_group, make_app, make_rule):
    """两个分组、三个应用：DATA(/data) 与 TASK(/task) 在分组 A，NOGROUP(/no) 没有分组。"""
    group_a = make_group(code="GRP_A", name="分组A", sort=10)
    group_b = make_group(code="GRP_B", name="分组B", sort=20)
    data = make_app(code="DATA_SYS", name="数据", group_id=group_a.pk, sort=1)
    make_rule(data, "/data")
    task = make_app(code="TASK_SYS", name="任务", group_id=group_a.pk, sort=2)
    make_rule(task, "/task")
    no_group = make_app(code="NOGROUP_SYS", name="散落", sort=0)
    make_rule(no_group, "/no")
    return group_a, group_b, data, task, no_group


class TestPortalApps:
    def test_只有启用且显示且主规则启用的应用入选(self, make_group, make_app, make_rule):
        group, _b, data, task, no_group = make_tree(make_group, make_app, make_rule)
        make_app(code="HIDDEN_SYS", name="隐藏", group_id=group.pk, show_in_portal=False)
        make_app(code="OFF_SYS", name="停用", group_id=group.pk, is_active=False)
        paths = portal_apps({data.pk, task.pk, no_group.pk})
        assert paths == {data.pk: "/data", task.pk: "/task", no_group.pk: "/no"}

    def test_主规则停用的应用不进菜单(self, make_app, make_rule):
        app = make_app()
        make_rule(app, "/data", is_active=False)
        assert portal_apps({app.pk}) == {}

    def test_没有标记主规则时取id最小的启用规则(self, make_app, make_rule):
        app = make_app()
        make_rule(app, "/second", is_primary=False)
        make_rule(app, "/first", is_primary=False)
        assert portal_apps({app.pk}) == {app.pk: "/second"}

    def test_空授权范围(self, db):
        assert portal_apps(set()) == {}


class TestBuildPortalMenu:
    def test_分组排序与孤儿归入其他应用(self, make_group, make_app, make_rule):
        _group_a, _group_b, data, task, no_group = make_tree(make_group, make_app, make_rule)
        menu = build_portal_menu({data.pk, task.pk, no_group.pk})
        assert [group["code"] for group in menu] == ["GRP_A", "OTHER"]
        assert codes(menu)["GRP_A"] == ["DATA_SYS", "TASK_SYS"]
        assert codes(menu)["OTHER"] == ["NOGROUP_SYS"]

    def test_菜单项的形状与地址(self, make_app, make_rule):
        app = make_app(code="SHAPE_SYS", name="形状", description="说明文字", icon="data:image/png;base64,xx")
        make_rule(app, "/shape")
        menu = build_portal_menu({app.pk})
        assert menu == [{
            "code": "OTHER", "name": "其他应用", "icon": "",
            "apps": [{"code": "SHAPE_SYS", "name": "形状", "icon": "data:image/png;base64,xx",
                      "description": "说明文字", "url": "/shape/"}],
        }]

    def test_停用分组的下入其他应用(self, make_group, make_app, make_rule):
        group = make_group(code="DEAD_GRP", is_active=False)
        app = make_app(code="ORPHAN_SYS", group_id=group.pk)
        make_rule(app, "/orphan")
        menu = build_portal_menu({app.pk})
        assert codes(menu) == {"OTHER": ["ORPHAN_SYS"]}

    def test_空分组不返回(self, make_group, make_app, make_rule):
        make_group(code="EMPTY_GRP")
        app = make_app(code="ONLY_SYS")
        make_rule(app, "/only")
        assert [group["code"] for group in build_portal_menu({app.pk})] == ["OTHER"]

    def test_停用的分组被跳过后顺序仍正确(self, make_group, make_app, make_rule):
        make_group(code="G1", sort=10, is_active=False)
        group2 = make_group(code="G2", sort=20)
        make_group(code="OTHER", name="其他应用", sort=999, is_builtin=True)
        app = make_app(code="G2_APP", group_id=group2.pk)
        make_rule(app, "/g2")
        assert [group["code"] for group in build_portal_menu({app.pk})] == ["G2"]

    def test_预置分组缺失时孤儿仍有去处(self, make_app, make_rule):
        """init_data 还没执行：其他应用分组不存在，也要给应用一个可以渲染的分组。"""
        app = make_app(code="LOST_SYS")
        make_rule(app, "/lost")
        menu = build_portal_menu({app.pk})
        assert codes(menu) == {"OTHER": ["LOST_SYS"]}

    def test_空授权范围返回空菜单(self, db):
        assert build_portal_menu(set()) == []
