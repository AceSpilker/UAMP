"""授权范围与实时状态（服务层）：effective_status / code_problem 的判定顺序、筛选条件与之一致、
授权范围缓存、应用删除时的联动、给别的模块用的统计。不启动 HTTP。"""
import pytest
from django.utils import timezone

from apps.authorization.models import AuthCode, AuthCodeApplication
from apps.authorization.services import (
    app_code_stats,
    authorized_app_ids,
    authz_snapshot,
    code_problem,
    dashboard_stats,
    effective_status,
    invalidate_authz_cache,
    remove_app_from_codes,
    session_problem,
    verify,
)
from apps.authorization.services.authz import EFFECTIVE_STATUSES, status_conditions
from common import cache
from common.cache import Keys

from .conftest import UA, minutes

pytestmark = pytest.mark.django_db


# ------------------------------------------------------------------ 实时状态
def test_effective_status_follows_the_fixed_order(make_code) -> None:
    assert effective_status(make_code(status=2, expire_at=minutes(-1))[0]) == "disabled"            # 已禁用先于已过期
    assert effective_status(make_code(expire_at=minutes(-1), max_usage=1, usage_count=1)[0]) == "expired"
    assert effective_status(make_code(max_usage=1, usage_count=1)[0]) == "exhausted"
    assert effective_status(make_code(status=0, start_at=minutes(60))[0]) == "pending"              # 待启用先于未生效
    assert effective_status(make_code(start_at=minutes(60))[0]) == "not_started"
    assert effective_status(make_code()[0]) == "active"


@pytest.mark.parametrize(
    "kwargs,expected",
    [
        ({"status": 2}, 20002),
        ({"status": 0}, 20005),
        ({"start_at": minutes(60)}, 20004),
        ({"expire_at": minutes(-1)}, 20003),
        ({"max_usage": 1, "usage_count": 1}, 20006),
        ({}, None),
    ],
)
def test_code_problem_matches_the_same_order(make_code, kwargs: dict, expected: int | None) -> None:
    code, _plain = make_code(**kwargs)
    assert code_problem(code) == expected


def test_status_conditions_agree_with_effective_status(make_code) -> None:
    """列表筛选用的查询条件必须与逐条计算出来的状态一致（CODE-002）。"""
    make_code(status=2, expire_at=minutes(-1))
    make_code(expire_at=minutes(-1), max_usage=1, usage_count=1)
    make_code(max_usage=1, usage_count=1)
    make_code(status=0)
    make_code(status=0, start_at=minutes(60))
    make_code(start_at=minutes(60))
    make_code(expire_at=minutes(30))
    make_code()

    conditions = status_conditions(timezone.now())
    seen: set[int] = set()
    for status in EFFECTIVE_STATUSES:
        ids = set(AuthCode.objects.filter(conditions[status]).values_list("id", flat=True))
        expected = {code.pk for code in AuthCode.objects.all() if effective_status(code) == status}
        assert ids == expected, status
        seen |= ids
    assert seen == set(AuthCode.objects.values_list("id", flat=True))       # 每个授权码只落在一个状态里


# ------------------------------------------------------------------ 授权范围
def test_authorized_app_ids_contains_only_enabled_apps(make_code, make_app) -> None:
    enabled = make_app()
    disabled = make_app(is_active=False)
    code, _plain = make_code(apps=[enabled, disabled])

    assert authorized_app_ids(code.pk) == {enabled.pk}
    assert authorized_app_ids(code) == {enabled.pk}                           # 传 id 或记录都可以


def test_scope_cache_is_invalidated_on_change(make_code, make_app) -> None:
    app = make_app()
    code, _plain = make_code()
    key = Keys.authz(code.pk)

    assert authorized_app_ids(code.pk) == set()
    assert cache.get(key)["apps"] == []                                      # 未命中后回填
    AuthCodeApplication.objects.create(code=code, application=app)
    assert authorized_app_ids(code.pk) == set()                              # 缓存里还是旧数据
    invalidate_authz_cache(code.pk)
    assert authorized_app_ids(code.pk) == {app.pk}


def test_disabled_or_deleted_code_has_no_scope(make_code, app_with_rule) -> None:
    code, _plain = make_code(apps=[app_with_rule], status=2)
    assert authorized_app_ids(code.pk) == set()                              # 未启用的授权码没有可访问范围

    code.status = 1
    code.save(update_fields=["status"])
    invalidate_authz_cache(code.pk)
    assert authorized_app_ids(code.pk) == {app_with_rule.pk}

    code.delete()
    invalidate_authz_cache(code.pk)
    assert authorized_app_ids(code.pk) == set()
    assert authz_snapshot(code.pk)["exists"] is False


def test_remove_app_from_codes(make_code, make_app) -> None:
    removed_app = make_app()
    kept_app = make_app()
    first, _first_plain = make_code(apps=[removed_app, kept_app])
    second, _second_plain = make_code(apps=[removed_app])
    assert authorized_app_ids(first.pk) == {removed_app.pk, kept_app.pk}     # 先把缓存预热成旧数据

    remove_app_from_codes(removed_app.pk)

    assert not AuthCodeApplication.objects.filter(application=removed_app).exists()
    links = list(AuthCodeApplication.all_objects.filter(application=removed_app))
    assert len(links) == 2 and all(link.is_deleted and link.deleted_id == link.pk for link in links)
    assert authorized_app_ids(first.pk) == {kept_app.pk}                     # 在线会话的下一次请求即按新范围判断
    assert authorized_app_ids(second.pk) == set()


def test_session_problem_only_looks_at_status_and_validity(make_code) -> None:
    live, _plain = make_code()
    assert session_problem(authz_snapshot(live.pk)) is None

    exhausted, _plain = make_code(max_usage=1, usage_count=1)
    assert session_problem(authz_snapshot(exhausted.pk)) is None             # 使用次数用完不结束已建立的会话

    not_started, _plain = make_code(start_at=minutes(60))
    assert session_problem(authz_snapshot(not_started.pk)) is None

    disabled, _plain = make_code(status=2)
    assert session_problem(authz_snapshot(disabled.pk)) == "CODE_DISABLED"

    expired, _plain = make_code(expire_at=minutes(-1))
    assert session_problem(authz_snapshot(expired.pk)) == "CODE_EXPIRED"

    deleted, _plain = make_code()
    deleted.delete()
    invalidate_authz_cache(deleted.pk)
    assert session_problem(authz_snapshot(deleted.pk)) == "CODE_DELETED"


# ------------------------------------------------------------------ 给别的模块用的统计
def test_app_code_stats(make_code, make_app, app_with_rule) -> None:
    unassigned = make_app()
    _first, first_plain = make_code(apps=[app_with_rule])
    _second, second_plain = make_code(apps=[app_with_rule])
    deleted, _plain = make_code(apps=[app_with_rule])
    deleted.delete()                                                         # 已删除的授权码不算
    verify(first_plain, "10.0.0.1", UA)
    verify(second_plain, "10.0.0.2", UA)

    assert app_code_stats(app_with_rule.pk) == {"code_count": 2, "online_sessions": 2}
    assert app_code_stats(unassigned.pk) == {"code_count": 0, "online_sessions": 0}


def test_dashboard_stats(make_code) -> None:
    make_code()
    make_code()                                                              # 正常 ×2
    make_code(expire_at=minutes(3 * 24 * 60))                                # 正常，3 天后过期
    make_code(expire_at=minutes(10 * 24 * 60))                               # 正常，不在 7 天内
    make_code(status=2)
    make_code(status=2)
    make_code(status=2)                                                      # 已禁用 ×3
    make_code(expire_at=minutes(-1))                                         # 已过期
    make_code(status=0)                                                      # 待启用

    assert dashboard_stats() == {"total": 9, "active": 4, "disabled": 3, "expiring_7d": 1}
