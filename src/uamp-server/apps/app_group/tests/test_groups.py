"""分组管理：预置分组的幂等初始化、增删改、排序、删除保护。"""
import pytest

from apps.app_group.models import AppGroup
from apps.app_group.services import (
    PRESET_GROUPS,
    create_group,
    delete_group,
    get_group,
    init_data,
    list_groups,
    sort_groups,
    update_group,
)
from common.exceptions.errors import BizError

pytestmark = pytest.mark.django_db


# ---------------------------------------------------------------- init_data
class TestInitData:
    def test_首次初始化写入五个预置分组(self, db):
        created = init_data()
        assert sorted(created) == sorted(code for code, _n, _d, _s in PRESET_GROUPS)
        by_code = {group.code: group for group in AppGroup.objects.all()}
        assert len(by_code) == 5
        assert all(group.is_builtin and group.is_active for group in by_code.values())
        assert by_code["DATA_MGMT"].sort == 10 and by_code["DATA_MGMT"].name == "数据管理"
        assert by_code["BIZ_MGMT"].sort == 20
        assert by_code["OPS_TOOL"].sort == 30
        assert by_code["DEV_TOOL"].sort == 40
        assert by_code["OTHER"].sort == 999 and "其他" in by_code["OTHER"].name

    def test_重复执行是幂等的(self, db):
        init_data()
        assert init_data() == []
        assert AppGroup.objects.count() == 5

    def test_已有分组原样保留(self, db):
        group = AppGroup.objects.create(code="DATA_MGMT", name="我的数据分组", sort=77, is_builtin=False)
        assert sorted(init_data()) == ["BIZ_MGMT", "DEV_TOOL", "OPS_TOOL", "OTHER"]   # 只补缺失的预置分组
        group.refresh_from_db()
        assert group.name == "我的数据分组" and group.sort == 77 and group.is_builtin is False

    def test_只剩已删除行时恢复并复位排序(self, db):
        group = AppGroup.objects.create(code="OTHER", name="", description="", sort=3, is_builtin=False,
                                        is_active=False)
        group.delete()
        created = init_data()
        assert "OTHER" in created
        group.refresh_from_db()
        assert group.is_deleted is False and group.is_builtin is True and group.is_active is True
        assert group.sort == 999                                          # 恢复的 OTHER 仍然排在最后
        assert group.name == "其他应用" and group.description             # 空名称与说明补预置值

    def test_恢复时保留非空名称与说明(self, db):
        group = AppGroup.objects.create(code="OPS_TOOL", name="运维们", description="自建说明")
        group.delete()
        init_data()
        group.refresh_from_db()
        assert group.name == "运维们" and group.description == "自建说明"


# ---------------------------------------------------------------- 增删改
class TestGroupCrud:
    def test_创建分组(self, db):
        group = create_group({"code": "REPORT", "name": "报表", "sort": 5, "is_active": True})
        assert group.pk and group.is_builtin is False

    def test_编码重复返回10003(self, db):
        create_group({"code": "REPORT", "name": "报表"})
        with pytest.raises(BizError) as excinfo:
            create_group({"code": "REPORT", "name": "另一组"})
        assert excinfo.value.code == 10003

    def test_已删除分组的编码仍然占用(self, db):
        group = create_group({"code": "GONE", "name": "删掉的"})
        delete_group(group)
        with pytest.raises(BizError) as excinfo:
            create_group({"code": "GONE", "name": "顶替"})
        assert excinfo.value.code == 10003

    def test_名称重复返回10003(self, db, make_group):
        make_group(code="FIRST_GRP", name="重名组")
        with pytest.raises(BizError) as excinfo:
            create_group({"code": "SECOND_GRP", "name": "重名组"})
        assert excinfo.value.code == 10003
        assert "分组名称 重名组 已存在" in str(excinfo.value.data)

    def test_已删除分组的名称可以复用(self, db):
        group = create_group({"code": "RECYCLE", "name": "可复用名"})
        delete_group(group)
        reused = create_group({"code": "RECYCLE2", "name": "可复用名"})
        assert reused.pk and reused.name == "可复用名"

    def test_更新分组(self, db, make_group):
        group = make_group()
        updated = update_group(group, {"name": "新名字", "sort": 8, "is_active": False})
        updated.refresh_from_db()
        assert updated.name == "新名字" and updated.sort == 8 and updated.is_active is False

    def test_更新为其他分组的名称返回10003(self, db, make_group):
        make_group(code="OCCUPIED_GRP", name="被占用名")
        group = make_group(code="RENAMED_GRP", name="原名字")
        with pytest.raises(BizError) as excinfo:
            update_group(group, {"name": "被占用名"})
        assert excinfo.value.code == 10003 and "分组名称 被占用名 已存在" in str(excinfo.value.data)
        group.refresh_from_db()
        assert group.name == "原名字"                                          # 查重失败不落库

    def test_更新保留自身名称不受查重限制(self, db, make_group):
        group = make_group(code="SELF_GRP", name="原名")
        updated = update_group(group, {"name": "原名", "sort": 3})
        assert updated.pk == group.pk and updated.sort == 3

    def test_内置分组不可删除(self, db):
        group = AppGroup.objects.create(code="BUILTIN", name="内置", is_builtin=True)
        with pytest.raises(BizError) as excinfo:
            delete_group(group)
        assert excinfo.value.code == 10003 and "内置分组不可删除" in str(excinfo.value.data)

    def test_有应用的分组不可删除(self, db, make_group, make_app):
        group = make_group()
        from apps.application.models import Application

        Application.objects.create(code="STUCK_SYS", name="滞留应用", group_id=group.pk)
        with pytest.raises(BizError) as excinfo:
            delete_group(group)
        assert excinfo.value.code == 10003 and "1 个应用" in str(excinfo.value.data)

    def test_空的自定义分组可以删除(self, db, make_group):
        group = make_group()
        delete_group(group)
        group.refresh_from_db()
        # 分组表没有 deleted_id 列（编码唯一约束本身就把已删除的编码占住，见 test_已删除分组的编码仍然占用）
        assert group.is_deleted

    def test_详情不存在返回10002(self, db):
        with pytest.raises(BizError) as excinfo:
            get_group(999999)
        assert excinfo.value.code == 10002


# ---------------------------------------------------------------- 排序与列表
class TestSortAndList:
    def test_批量排序(self, db, make_group):
        first, second = make_group(), make_group()
        sort_groups([{"id": first.pk, "sort": 50}, {"id": second.pk, "sort": 10}])
        assert [group.pk for group in list_groups()] == [second.pk, first.pk]

    def test_排序包含不存在的分组(self, db, make_group):
        make_group()
        with pytest.raises(BizError) as excinfo:
            sort_groups([{"id": 999999, "sort": 1}])
        assert excinfo.value.code == 10002

    def test_列表带组内应用数(self, db, make_group, make_app):
        from apps.application.models import Application

        group = make_group()
        Application.objects.create(code="COUNTED_SYS", name="计数", group_id=group.pk)
        counts = {item.pk: getattr(item, "app_count", None) for item in list_groups()}
        assert counts[group.pk] == 1


# ---------------------------------------------------------------- 接口
class TestGroupApi:
    def test_列表不分页(self, admin_client, db):
        resp = admin_client.get("/api/v1/manage/app-groups/")
        body = resp.json()
        assert body["code"] == 0 and isinstance(body["data"], list)      # 不分页：data 直接是数组

    def test_新增与详情(self, admin_client, db):
        resp = admin_client.post("/api/v1/manage/app-groups/",
                                 {"code": "API_GRP", "name": "接口分组", "sort": 3}, format="json")
        body = resp.json()
        assert body["code"] == 0 and body["data"]["is_builtin"] is False
        detail = admin_client.get(f"/api/v1/manage/app-groups/{body['data']['id']}/").json()
        assert detail["data"]["code"] == "API_GRP"

    def test_编码重复的接口返回10003(self, admin_client, db):
        create_group({"code": "DUP_GRP", "name": "第一组"})
        resp = admin_client.post("/api/v1/manage/app-groups/", {"code": "DUP_GRP", "name": "第二组"}, format="json")
        assert resp.json()["code"] == 10003

    def test_名称重复的接口返回10003(self, admin_client, db):
        create_group({"code": "DUP_NAME_GRP", "name": "接口重名"})
        resp = admin_client.post("/api/v1/manage/app-groups/", {"code": "FRESH_GRP", "name": "接口重名"}, format="json")
        assert resp.json()["code"] == 10003

    def test_编辑接口忽略编码(self, admin_client, db, make_group):
        group = make_group(code="KEEP_GRP")
        resp = admin_client.put(f"/api/v1/manage/app-groups/{group.pk}/",
                                {"code": "CHANGED", "name": "改名"}, format="json")
        body = resp.json()
        assert body["code"] == 0 and body["data"]["code"] == "KEEP_GRP" and body["data"]["name"] == "改名"

    def test_内置分组不可删除的接口返回10003(self, admin_client, db):
        builtin = AppGroup.objects.create(code="API_BUILTIN", name="内置", is_builtin=True)
        resp = admin_client.delete(f"/api/v1/manage/app-groups/{builtin.pk}/")
        assert resp.json()["code"] == 10003

    def test_排序接口(self, admin_client, db, make_group):
        first, second = make_group(), make_group()
        resp = admin_client.put("/api/v1/manage/app-groups/sort/",
                                {"orders": [{"id": first.pk, "sort": 9}, {"id": second.pk, "sort": 1}]},
                                format="json")
        assert resp.json()["code"] == 0
        assert [group.pk for group in list_groups()] == [second.pk, first.pk]

    def test_PATCH不受支持(self, admin_client, db, make_group):
        group = make_group()
        resp = admin_client.patch(f"/api/v1/manage/app-groups/{group.pk}/", {"name": "x"}, format="json")
        assert resp.status_code == 405
