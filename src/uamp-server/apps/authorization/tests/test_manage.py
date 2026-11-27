"""授权码管理接口：生成与自定义、实时状态列表、编辑校验、启停、延期、重新签发、强制下线、授权分配、删除。

接口层测试：用登录的管理员客户端（拥有全部权限点）调用 /api/v1/manage/auth-codes/…，按契约断言字段形状、
错误码与对在线会话的影响。明文只出现在生成与重新签发的响应里。
"""
import datetime
from unittest import mock

import pytest

from apps.authorization.models import AuthCode, AuthCodeApplication
from apps.authorization.services.code import BODY_LENGTH, hash_code
from apps.permission.models import AuthSession
from apps.permission.services.session import SessionStore
from common.utils.time import format_dt
from conftest import api_url, login

from .conftest import minutes

pytestmark = pytest.mark.django_db

CODES_URL = api_url("auth-codes/")
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def code_url(code_id: int, suffix: str = "") -> str:
    return f"{CODES_URL}{code_id}/{suffix}"


def payload(**overrides) -> dict:
    base = {"kind": "generated", "name": "合作伙伴-A", "remark": "对接测试"}
    base.update(overrides)
    return base


def post_codes(client, expected: int = 200, **overrides) -> dict:
    resp = client.post(CODES_URL, payload(**overrides), format="json")
    assert resp.status_code == expected, resp.content
    return resp.json()


def get_json(client, url: str, expected: int = 200) -> dict:
    resp = client.get(url)
    assert resp.status_code == expected, resp.content
    return resp.json()


def put_json(client, url: str, data: dict, expected: int = 200) -> dict:
    resp = client.put(url, data, format="json")
    assert resp.status_code == expected, resp.content
    return resp.json()


def post_json(client, url: str, data: dict | None = None, expected: int = 200) -> dict:
    resp = client.post(url, data or {}, format="json")
    assert resp.status_code == expected, resp.content
    return resp.json()


def session_of(code, ip: str = "10.0.0.8") -> tuple:
    return SessionStore.create(code, ip, "Chrome/131 test")


def fields_of(data: dict) -> dict:
    assert data["code"] == 10001, data
    return {item["field"]: item["message"] for item in data["data"]["errors"]}


# ------------------------------------------------------------------ 生成
def test_create_generated_batch(admin_client, make_app) -> None:
    app = make_app()
    data = post_codes(admin_client, count=3, prefix="partner", app_ids=[app.pk])["data"]

    assert data["count"] == 3 and len(data["codes"]) == 3
    plaintexts = [item["code"] for item in data["codes"]]
    assert len(set(plaintexts)) == 3                                   # 互不相同（AUTH-018）
    for plain in plaintexts:
        assert plain.startswith("PARTNER") and len(plain) == len("PARTNER") + BODY_LENGTH
        assert not set("ILOU") & set(plain[len("PARTNER"):])           # 字符集不含 I、L、O、U

    listing = get_json(admin_client, CODES_URL)["data"]
    assert listing["total"] == 3
    item = listing["list"][0]
    assert item["kind"] == "generated" and item["prefix"] == "PARTNER"
    assert item["status"] == "pending" and item["usage_count"] == 0    # 生成后默认待启用
    assert item["code_hint"].endswith("-*****") and len(item["code_hint"]) == 11
    assert item["app_count"] == 1 and item["apps"][0]["id"] == app.pk
    assert item["online_sessions"] == 0 and item["name"] == "合作伙伴-A"
    assert item["created_at"] and item["updated_at"]
    for plain in plaintexts:                                           # 明文只出现在生成响应里（AUTH-016）
        assert plain not in str(listing)


def test_create_generated_defaults(admin_client, app_with_rule) -> None:
    data = post_codes(admin_client, enable_now=True, remark="")["data"]  # kind 默认 generated，count 默认 1
    assert data["count"] == 1
    item = get_json(admin_client, code_url(data["codes"][0]["id"]))["data"]
    assert item["status"] == "active"                                  # 勾选"生成后立即启用"则为正常（AUTH-019）
    assert item["prefix"] == "UAMP"                                    # 前缀留空取系统参数 authcode.prefix
    assert item["max_usage"] == 0 and item["max_concurrent_sessions"] == 0
    assert item["remark"] == "" and item["expire_at"] is None and item["start_at"] is None


def test_create_batch_limit(admin_client) -> None:
    assert post_codes(admin_client, count=100)["data"]["count"] == 100  # 一次最多 100 个（AUTH-019）
    fields = fields_of(post_codes(admin_client, count=101, expected=400))
    assert "count" in fields


def test_create_custom_rules(admin_client, team_code) -> None:
    data = post_codes(admin_client, kind="custom", code=f" {team_code.lower()} ", name="自定义授权码")["data"]
    assert data["count"] == 1
    item = get_json(admin_client, code_url(data["codes"][0]["id"]))["data"]
    assert item["kind"] == "custom" and item["code_hint"] == "TEAM-****"    # 掩码取前 4 位
    assert item["prefix"] is None and item["status"] == "pending"

    conflict = post_codes(admin_client, kind="custom", code=team_code, name="重复", expected=409)
    assert conflict["code"] == 20015                                   # 已被使用（CODE-008）

    for bad in ("ABCDEFGH", "12345678", "AB12", "AAAA1234", "AB123456", "A1" * 17):
        result = post_codes(admin_client, kind="custom", code=bad, name="不合法", expected=422)
        assert result["code"] == 20014 and result["data"]["detail"], bad    # data.detail 给出具体原因（CODE-007）

    fields = fields_of(post_codes(admin_client, kind="custom", code=team_code, count=2, name="批量", expected=400))
    assert "count" in fields                                           # 自定义授权码不参与批量
    fields = fields_of(post_codes(admin_client, kind="custom", name="缺明文", expected=400))
    assert "code" in fields


def test_create_custom_still_taken_after_delete(admin_client, team_code) -> None:
    first = post_codes(admin_client, kind="custom", code=team_code, name="第一张")["data"]
    assert admin_client.delete(code_url(first["codes"][0]["id"])).status_code == 200
    again = post_codes(admin_client, kind="custom", code=team_code, name="再录一次", expected=409)
    assert again["code"] == 20015                                      # 已逻辑删除的授权码仍然占用（CODE-008）


def test_custom_disabled_by_param(admin_client, team_code) -> None:
    with mock.patch("apps.authorization.services.manage.get_config", return_value=False):
        result = post_codes(admin_client, kind="custom", code=team_code, name="自定义", expected=403)
    assert result["code"] == 20016                                     # 未开放自定义授权码（CODE-009）


# ------------------------------------------------------------------ 列表与详情
def test_list_filters(admin_client, make_code) -> None:
    make_code(name="数据合作")
    make_code(name="运维合作")
    expired, _p1 = make_code(name="过期码", expire_at=minutes(-5))
    disabled, _p2 = make_code(name="禁用码", status=2)
    pending, _p3 = make_code(name="待启用码", status=0)
    make_code(name="即将过期", expire_at=minutes(3 * 24 * 60))
    make_code(name="远期", expire_at=minutes(30 * 24 * 60), usage_count=7)

    keyword = get_json(admin_client, f"{CODES_URL}?keyword=数据")["data"]
    assert keyword["total"] == 1 and keyword["list"][0]["name"] == "数据合作"

    assert get_json(admin_client, f"{CODES_URL}?status=expired")["data"]["list"][0]["id"] == expired.pk
    assert get_json(admin_client, f"{CODES_URL}?status=disabled")["data"]["list"][0]["id"] == disabled.pk
    assert get_json(admin_client, f"{CODES_URL}?status=pending")["data"]["list"][0]["id"] == pending.pk
    assert get_json(admin_client, f"{CODES_URL}?status=active")["data"]["total"] == 4  # 实时状态
    assert get_json(admin_client, f"{CODES_URL}?status=nope", expected=400)["code"] == 10001

    listed = get_json(admin_client, f"{CODES_URL}?ordering=-usage_count")["data"]["list"]
    assert listed[0]["usage_count"] == 7 and listed[0]["name"] == "远期"

    window = f"start_time={format_dt(minutes(-24 * 60))}&end_time={format_dt(minutes(60))}"
    assert get_json(admin_client, f"{CODES_URL}?{window}")["data"]["total"] == 7
    assert get_json(admin_client, f"{CODES_URL}?end_time=2020-01-01 00:00:00")["data"]["total"] == 0
    assert get_json(admin_client, f"{CODES_URL}?start_time=2020/01/01", expected=400)["code"] == 10001


def test_retrieve_masks_plaintext(admin_client, make_code) -> None:
    _code, plain = make_code()
    code_id = get_json(admin_client, CODES_URL)["data"]["list"][0]["id"]
    detail = get_json(admin_client, code_url(code_id))["data"]
    assert plain not in str(detail)                                    # 详情只有掩码（AUTH-016）
    assert detail["code_hint"].endswith("-*****") and "code_hash" not in detail
    assert detail["online_sessions"] == 0 and detail["app_count"] == 0 and detail["apps"] == []


def test_retrieve_unknown_id(admin_client) -> None:
    assert get_json(admin_client, f"{CODES_URL}999999/", expected=404)["code"] == 10002


# ------------------------------------------------------------------ 编辑
def update_body(code, **overrides) -> dict:
    body = {
        "name": code.name,
        "remark": "",
        "start_at": None,
        "expire_at": None,
        "max_usage": 10,
        "max_concurrent_sessions": 0,
        "session_duration_minutes": 60,
    }
    body.update(overrides)
    # 入参只接受 YYYY-MM-DD HH:mm:ss（北京时间）：datetime 对象会被渲染成 ISO 8601 而被拒（10001）
    return {key: format_dt(value) if isinstance(value, datetime.datetime) else value for key, value in body.items()}


def test_update_validations(admin_client, make_code) -> None:
    code, _plain = make_code(max_usage=10, usage_count=5, start_at=minutes(60))

    body = update_body(code, max_usage=3)                              # 低于已用次数 5
    assert "max_usage" in fields_of(put_json(admin_client, code_url(code.pk), body, expected=400))  # CODE-001

    body = update_body(code, session_duration_minutes=525601)          # 超过 session.max_duration_minutes
    assert "session_duration_minutes" in fields_of(put_json(admin_client, code_url(code.pk), body, expected=400))
    body = update_body(code, session_duration_minutes=0)
    assert "session_duration_minutes" in fields_of(put_json(admin_client, code_url(code.pk), body, expected=400))

    body = update_body(code, start_at=minutes(60), expire_at=minutes(30))   # 结束时间早于生效时间
    assert "expire_at" in fields_of(put_json(admin_client, code_url(code.pk), body, expected=400))

    data = put_json(admin_client, code_url(code.pk), update_body(code))
    assert data["data"]["name"] == code.name and data["data"]["max_usage"] == 10
    assert data["data"]["session_duration_minutes"] == 60

    incomplete = {"name": "缺字段"}                                     # 数值上限必填：漏填会让"不限"悄悄生效
    fields = fields_of(put_json(admin_client, code_url(code.pk), incomplete, expected=400))
    assert {"max_usage", "max_concurrent_sessions", "session_duration_minutes"} <= set(fields)


def test_update_shortening_ends_sessions(admin_client, make_code, app_with_rule) -> None:
    code, _plain = make_code(apps=[app_with_rule], expire_at=minutes(60))
    first, _t1 = session_of(code, "10.0.0.1")
    second, _t2 = session_of(code, "10.0.0.2")

    body = update_body(code, expire_at=minutes(-1))
    data = put_json(admin_client, code_url(code.pk), body)

    assert data["data"]["status"] == "expired"
    assert AuthSession.objects.get(pk=first.id).end_reason == "CODE_EXPIRED"   # 缩短有效期使会话随之失效
    assert AuthSession.objects.get(pk=second.id).end_reason == "CODE_EXPIRED"


# ------------------------------------------------------------------ 启用与禁用
def test_enable_conditions(admin_client, make_code) -> None:
    pending, _plain = make_code(status=0)
    assert post_json(admin_client, code_url(pending.pk, "enable/"))["data"]["status"] == "active"

    expired, _plain = make_code(status=0, expire_at=minutes(-1))
    denied = post_json(admin_client, code_url(expired.pk, "enable/"), expected=409)
    assert denied["code"] == 10003 and "过期" in denied["data"]["detail"]

    exhausted, _plain = make_code(status=0, max_usage=1, usage_count=1)
    assert post_json(admin_client, code_url(exhausted.pk, "enable/"), expected=409)["code"] == 10003

    disabled, _plain = make_code(status=2)
    assert post_json(admin_client, code_url(disabled.pk, "enable/"))["data"]["status"] == "active"


def test_disable_ends_sessions(admin_client, make_code, app_with_rule) -> None:
    code, _plain = make_code(apps=[app_with_rule])
    store, _token = session_of(code)

    assert post_json(admin_client, code_url(code.pk, "disable/"))["data"]["status"] == "disabled"
    assert AuthSession.objects.get(pk=store.id).end_reason == "CODE_DISABLED"  # 禁用使会话全部失效
    assert post_json(admin_client, code_url(code.pk, "enable/"))["data"]["status"] == "active"


# ------------------------------------------------------------------ 延期与提前失效
def test_extend(admin_client, make_code) -> None:
    code, _plain = make_code(expire_at=minutes(-1))

    future = minutes(7 * 24 * 60)
    ended = post_json(admin_client, code_url(code.pk, "extend/"), {"expire_at": format_dt(future)})
    assert ended["data"]["expire_at"] == format_dt(future)
    assert get_json(admin_client, code_url(code.pk))["data"]["status"] == "active"     # 延期后立即可用（AUTH-029）

    store, _token = session_of(code, "10.0.0.1")

    unlimited = post_json(admin_client, code_url(code.pk, "extend/"), {"expire_at": None})
    assert unlimited["data"]["expire_at"] is None                                      # null = 永久有效

    past = minutes(-2)
    shortened = post_json(admin_client, code_url(code.pk, "extend/"), {"expire_at": format_dt(past)})
    assert shortened["data"]["expire_at"] == format_dt(past)
    assert AuthSession.objects.get(pk=store.id).end_reason == "CODE_EXPIRED"           # 缩短到当前之前 = 提前失效

    early, _plain = make_code(start_at=minutes(60))
    fields = fields_of(post_json(admin_client, code_url(early.pk, "extend/"), {"expire_at": minutes(30)}, expected=400))
    assert "expire_at" in fields


# ------------------------------------------------------------------ 重新签发
def test_reissue_generated(admin_client, make_code, app_with_rule) -> None:
    code, old_plain = make_code(apps=[app_with_rule], expire_at=minutes(60), max_usage=5)
    store, _token = session_of(code)

    data = post_json(admin_client, code_url(code.pk, "reissue/"), {"kind": "generated"})["data"]
    new_plain = data["code"]
    assert new_plain != old_plain and data["kind"] == "generated"
    assert data["id"] == code.pk and data["code_hint"].endswith("-*****")

    row = AuthSession.objects.get(pk=store.id)
    assert (row.status, row.end_reason) == ("revoked", "CODE_REISSUED")                # 会话全部失效（AUTH-028）

    detail = get_json(admin_client, code_url(code.pk))["data"]
    assert detail["name"] == code.name and detail["max_usage"] == 5                    # 其他参数不变
    assert detail["expire_at"] == format_dt(code.expire_at) and detail["app_count"] == 1
    assert AuthCode.objects.get(pk=code.pk).code_hash == hash_code(new_plain)
    assert not AuthCode.objects.filter(code_hash=hash_code(old_plain)).exists()        # 旧明文作废


def test_reissue_custom(admin_client, make_code, team_code) -> None:
    code, _old = make_code()
    data = post_json(admin_client, code_url(code.pk, "reissue/"),
                     {"kind": "custom", "code": team_code.lower()})["data"]
    assert data["kind"] == "custom" and data["code"] == team_code
    assert data["code_hint"] == "TEAM-****"
    item = get_json(admin_client, code_url(code.pk))["data"]
    assert item["kind"] == "custom" and item["prefix"] is None

    bad = post_json(admin_client, code_url(code.pk, "reissue/"), {"kind": "custom", "code": "ABCDEFGH"}, expected=422)
    assert bad["code"] == 20014

    missing = post_json(admin_client, code_url(code.pk, "reissue/"), {"kind": "custom"}, expected=400)
    assert "code" in fields_of(missing)


def test_reissue_batch(admin_client, make_code, team_code) -> None:
    first, first_plain = make_code(name="第一批")
    second, second_plain = make_code(name="第一批")
    custom, _custom_plain = make_code(kind="custom", plain=team_code, name="自定义")

    data = post_json(admin_client, f"{CODES_URL}reissue/", {"ids": [first.pk, second.pk], "kind": "generated"})["data"]
    assert data["count"] == 2
    new_plaintexts = {item["id"]: item["code"] for item in data["codes"]}
    assert new_plaintexts[first.pk] != first_plain and new_plaintexts[second.pk] != second_plain
    for code_id, old_plain in ((first.pk, first_plain), (second.pk, second_plain)):
        assert AuthCode.objects.get(pk=code_id).code_hash == hash_code(new_plaintexts[code_id])
        assert not AuthCode.objects.filter(code_hash=hash_code(old_plain)).exists()    # 旧明文全部作废（CODE-010）

    missing = post_json(admin_client, f"{CODES_URL}reissue/", {"ids": [999999], "kind": "generated"}, expected=404)
    assert missing["code"] == 10002

    mixed_ids = {"ids": [first.pk, custom.pk], "kind": "generated"}
    mixed = post_json(admin_client, f"{CODES_URL}reissue/", mixed_ids, expected=409)
    assert mixed["code"] == 10003                                                      # 批量只限系统生成

    custom_ids = {"ids": [first.pk], "kind": "custom"}
    fields = fields_of(post_json(admin_client, f"{CODES_URL}reissue/", custom_ids, expected=400))
    assert "kind" in fields

    switched = post_json(admin_client, code_url(custom.pk, "reissue/"), {"kind": "generated"})["data"]
    assert switched["kind"] == "generated"                                             # 自定义码可以改为系统生成


# ------------------------------------------------------------------ 强制下线
def test_revoke_single_and_all(admin_client, make_code, app_with_rule) -> None:
    code, _plain = make_code(apps=[app_with_rule])
    one, _t1 = session_of(code, "10.0.0.1")
    two, _t2 = session_of(code, "10.0.0.2")

    result = post_json(admin_client, code_url(code.pk, "revoke-sessions/"), {"session_id": one.id})
    assert result["data"] == {"revoked": 1}
    assert AuthSession.objects.get(pk=one.id).end_reason == "REVOKED_BY_ADMIN"         # 只下线选中的会话（AUTH-027）
    assert AuthSession.objects.get(pk=two.id).status == "active"

    assert post_json(admin_client, code_url(code.pk, "revoke-sessions/"))["data"] == {"revoked": 1}
    assert AuthSession.objects.get(pk=two.id).end_reason == "REVOKED_BY_ADMIN"

    other, _other_plain = make_code(apps=[app_with_rule])
    other_session, _t3 = session_of(other, "10.0.0.3")
    foreign = {"session_id": other_session.id}
    denied = post_json(admin_client, code_url(code.pk, "revoke-sessions/"), foreign, expected=404)
    assert denied["code"] == 10002                                                     # 别的授权码的会话不能下线


# ------------------------------------------------------------------ 授权分配
def test_applications_roundtrip(admin_client, make_code, make_app) -> None:
    code, _plain = make_code()
    first = make_app(code="FIRST_SYS")
    second = make_app(code="SECOND_SYS", is_active=False)      # 已停用的应用也可以授权（重新启用后自动恢复）

    assert get_json(admin_client, code_url(code.pk, "applications/"))["data"] == {"app_ids": [], "online_sessions": 0}

    result = put_json(admin_client, code_url(code.pk, "applications/"), {"app_ids": [first.pk, second.pk]})["data"]
    assert result == {"affected_sessions": 0, "added": ["FIRST_SYS", "SECOND_SYS"], "removed": []}
    assert get_json(admin_client, code_url(code.pk, "applications/"))["data"]["app_ids"] == [first.pk, second.pk]

    fields = fields_of(put_json(admin_client, code_url(code.pk, "applications/"), {"app_ids": [999999]}, expected=400))
    assert "app_ids" in fields

    store, _token = session_of(code)
    result = put_json(admin_client, code_url(code.pk, "applications/"), {"app_ids": [second.pk]})["data"]
    assert result["affected_sessions"] == 1                                    # 保存前提示的在线会话数
    assert result["removed"] == ["FIRST_SYS"] and result["added"] == []

    from apps.authorization.services import authorized_app_ids

    assert authorized_app_ids(code.pk) == set()                                # 已停用的应用不在可访问范围
    links = list(AuthCodeApplication.all_objects.filter(code=code))
    assert len(links) == 2 and sum(1 for link in links if link.is_deleted) == 1  # 移除的关联打删除标记

    result = put_json(admin_client, code_url(code.pk, "applications/"), {"app_ids": [second.pk, first.pk]})["data"]
    assert result["added"] == ["FIRST_SYS"]                                    # 重新授权新建关联
    assert authorized_app_ids(code.pk) == {first.pk}                           # 缓存已失效，立即按新范围判断
    assert AuthSession.objects.get(pk=store.id).status == "active"             # 分配不结束会话（CODE-003）

    result = put_json(admin_client, code_url(code.pk, "applications/"), {"app_ids": []})["data"]
    assert result["removed"] == ["FIRST_SYS", "SECOND_SYS"]
    assert authorized_app_ids(code.pk) == set()                                # 移除最后一个应用（CODE-005）


# ------------------------------------------------------------------ 会话列表
def test_sessions_list(admin_client, make_code, app_with_rule) -> None:
    code, _plain = make_code(apps=[app_with_rule])
    first, _t1 = session_of(code, "10.0.0.1")
    second, _t2 = session_of(code, "10.0.0.2")
    second.close("ended", "LOGOUT")

    active = get_json(admin_client, code_url(code.pk, "sessions/"))["data"]    # 默认只显示 active
    assert (active["total"], active["page"], active["page_size"]) == (1, 1, 20)
    item = active["list"][0]
    assert item["id"] == first.id and item["status"] == "active" and item["ip"] == "10.0.0.1"
    assert item["device"].startswith("Chrome") and item["duration_minutes"] == code.session_duration_minutes
    assert item["created_at"] and item["last_seen_at"] and item["expires_at"]
    assert item["ended_at"] is None and item["end_reason"] is None

    every = get_json(admin_client, code_url(code.pk, "sessions/?status=all"))["data"]
    assert every["total"] == 2
    ended = next(row for row in every["list"] if row["id"] == second.id)
    assert ended["status"] == "ended" and ended["end_reason"] == "LOGOUT" and ended["ended_at"]

    assert get_json(admin_client, code_url(code.pk, "sessions/?status=ended"))["data"]["total"] == 1


# ------------------------------------------------------------------ 删除
def test_delete_code(admin_client, make_code, app_with_rule) -> None:
    code, plain = make_code(apps=[app_with_rule], name="待删除")
    store, _token = session_of(code)

    assert admin_client.delete(code_url(code.pk)).json() == {"code": 0, "message": "ok", "data": None}

    assert get_json(admin_client, code_url(code.pk), expected=404)["code"] == 10002
    assert get_json(admin_client, f"{CODES_URL}?keyword=待删除")["data"]["total"] == 0      # 列表不再出现
    assert not AuthCode.objects.filter(code_hash=hash_code(plain)).exists()                 # 验证视同不存在（CODE-006）

    row = AuthSession.objects.get(pk=store.id)
    assert (row.status, row.end_reason) == ("revoked", "CODE_DELETED")                      # 会话立即失效
    assert not AuthCodeApplication.objects.filter(code=code).exists()                       # 授权关联一并移除
    assert all(link.is_deleted for link in AuthCodeApplication.all_objects.filter(code=code))


# ------------------------------------------------------------------ 权限点
def test_actions_require_permissions(make_admin, make_code, app_with_rule) -> None:
    """高危操作单独授权：只有 auth:code:create 的管理员可以生成，不能删除或重新签发（PERM-003）。"""
    member = make_admin(permissions=("auth:code:create",))
    member_client = login(member.username)

    data = post_codes(member_client, count=1)["data"]
    code_id = data["codes"][0]["id"]

    resp = member_client.delete(code_url(code_id))
    assert resp.status_code == 403 and resp.json()["code"] == 10006

    resp = member_client.post(code_url(code_id, "reissue/"), {"kind": "generated"}, format="json")
    assert resp.status_code == 403 and resp.json()["code"] == 10006

    code, _plain = make_code(apps=[app_with_rule])
    resp = member_client.post(code_url(code.pk, "revoke-sessions/"), {}, format="json")
    assert resp.status_code == 403 and resp.json()["code"] == 10006
