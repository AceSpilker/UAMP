"""授权会话（服务层）：创建与加载、过期、续期与写库节流、吊销、授权码失效联动。

直接调用 SessionStore 与 access 的函数，不启动 HTTP。Redis 在测试里可能不可用：
读写缓存都是容错的，会话由数据库回查兜底，所以这些用例在有无 Redis 的环境下行为一致。
"""
from datetime import timedelta
from unittest import mock

import pytest
from django.utils import timezone

from apps.authorization.services import invalidate_authz_cache
from apps.permission.models import AuthSession
from apps.permission.services import (
    REASON_CODE_DELETED,
    REASON_CODE_DISABLED,
    REASON_CODE_EXPIRED,
    REASON_LOGOUT,
    SessionStore,
    hash_token,
    load_or_none,
    online_session_count,
    revoke_code_sessions,
    revoke_session,
)

from .conftest import IP, UA, minutes

pytestmark = pytest.mark.django_db

DURATION = 120                                       # 会话时长（分钟）


def backdate(store, seconds: int) -> None:
    """把会话记录的最近活动时间拨回去，模拟"上次落库已经过了一会儿"。"""
    AuthSession.objects.filter(pk=store.id).update(last_seen_at=timezone.now() - timedelta(seconds=seconds))
    store.last_seen_at = timezone.now() - timedelta(seconds=seconds)


# ------------------------------------------------------------------ 创建与加载
def test_create_writes_row_and_returns_plaintext_once(make_code) -> None:
    code, _plain = make_code(session_duration_minutes=DURATION)

    store, token = SessionStore.create(code, IP, UA)

    row = AuthSession.objects.get(pk=store.id)
    assert row.token_hash == hash_token(token) and token not in row.token_hash      # 库里只有摘要
    assert row.code_id == code.pk and row.status == "active"
    assert row.duration_minutes == DURATION and row.ip == IP
    assert row.device.startswith("Chrome") and row.user_agent == UA[:512]
    assert row.expires_at - row.last_seen_at == timedelta(minutes=DURATION)
    assert len(token) >= 40                                                          # 32 字节随机数 urlsafe 编码


def test_create_caps_expiry_at_code_expiry(make_code) -> None:
    expire_at = minutes(30)
    code, _plain = make_code(session_duration_minutes=7 * 24 * 60, expire_at=expire_at)

    store, _token = SessionStore.create(code, IP, UA)

    assert AuthSession.objects.get(pk=store.id).expires_at == expire_at              # 不超过授权码的结束时间
    assert AuthSession.objects.get(pk=store.id).duration_minutes == 7 * 24 * 60      # 时长仍按授权码记在会话上


def test_load_roundtrip_and_rejects_invalid_tokens(make_code) -> None:
    code, _plain = make_code(session_duration_minutes=DURATION)
    store, token = SessionStore.create(code, IP, UA)

    loaded = SessionStore.load(token)
    assert loaded is not None and loaded.id == store.id and loaded.code_id == code.pk
    assert loaded.duration_minutes == DURATION
    assert load_or_none(token) is not None

    assert SessionStore.load(token + "x") is None
    assert SessionStore.load("") is None
    assert SessionStore.load(" ") is None
    assert SessionStore.load(token[:-1]) is None                                     # 摘要不同


def test_load_rejects_expired_or_ended_sessions(make_code) -> None:
    code, _plain = make_code()
    expired, token = SessionStore.create(code, IP, UA)
    AuthSession.objects.filter(pk=expired.id).update(expires_at=timezone.now() - timedelta(seconds=1))
    assert SessionStore.load(token) is None                                          # 过期即失效

    ended, other_token = SessionStore.create(code, "10.0.0.2", UA)
    ended.close("ended", REASON_LOGOUT)
    assert SessionStore.load(other_token) is None                                    # 退出后失效
    assert AuthSession.objects.get(pk=ended.id).end_reason == REASON_LOGOUT


def test_hash_token_is_deterministic_and_distinct(make_code) -> None:
    assert hash_token("abc") == hash_token("abc")
    assert hash_token("abc") != hash_token("abd")
    assert len(hash_token("abc")) == 64


# ------------------------------------------------------------------ 续期与写库节流
def test_activity_within_flush_window_does_not_touch_database(make_code) -> None:
    code, _plain = make_code(session_duration_minutes=DURATION)
    store, token = SessionStore.create(code, IP, UA)
    row = AuthSession.objects.get(pk=store.id)

    assert SessionStore.touch(store) is True                                         # 记一次活动：自动续期
    reloaded = AuthSession.objects.get(pk=store.id)
    assert (reloaded.last_seen_at, reloaded.expires_at) == (row.last_seen_at, row.expires_at)   # 60 秒内不落库

    loaded = SessionStore.load(token)
    # Redis 可用时拿到的是续期后的热数据，Redis 缺失时由数据库回查兜底拿到旧值；两种都表示请求不受影响
    assert loaded.expires_at >= row.expires_at


def test_activity_after_flush_interval_persists_renewal(make_code) -> None:
    code, _plain = make_code(session_duration_minutes=DURATION)
    store, token = SessionStore.create(code, IP, UA)
    original = AuthSession.objects.get(pk=store.id).expires_at
    backdate(store, 61)                                                             # 上次落库已过 60 秒

    loaded = SessionStore.load(token)
    assert loaded.record_activity() is True

    row = AuthSession.objects.get(pk=store.id)
    assert row.expires_at > original                                                # 过期时间顺延为"当前 + 会话时长"
    assert row.last_seen_at > timezone.now() - timedelta(seconds=10)                # 最近活动时间已落库
    assert SessionStore.load(token).expires_at == row.expires_at


def test_renewal_is_capped_at_code_expiry(make_code) -> None:
    expire_at = minutes(30)
    code, _plain = make_code(session_duration_minutes=60, expire_at=expire_at)
    store, token = SessionStore.create(code, IP, UA)
    assert AuthSession.objects.get(pk=store.id).expires_at == expire_at
    backdate(store, 61)

    assert SessionStore.load(token).record_activity() is True
    assert AuthSession.objects.get(pk=store.id).expires_at == expire_at             # 不晚于授权码的结束时间


def test_renew_disabled_keeps_expiry(make_code) -> None:
    code, _plain = make_code(session_duration_minutes=DURATION)
    store, token = SessionStore.create(code, IP, UA)
    original = AuthSession.objects.get(pk=store.id).expires_at
    backdate(store, 61)

    with mock.patch("apps.permission.services.session.get_config", return_value=False):
        assert SessionStore.load(token).record_activity() is True                   # session.renew_enabled 关闭

    row = AuthSession.objects.get(pk=store.id)
    assert row.expires_at == original                                               # 登录时间 + 会话时长到期
    assert row.last_seen_at > timezone.now() - timedelta(seconds=10)                # 活动时间仍然落库


# ------------------------------------------------------------------ 授权码失效联动
@pytest.mark.parametrize(
    "kwargs,expected",
    [
        ({"status": 2}, REASON_CODE_DISABLED),
        ({"expire_at": None}, None),
    ],
)
def test_code_problem_reports_only_status_and_validity(make_code, kwargs: dict, expected) -> None:
    code, _plain = make_code(session_duration_minutes=DURATION, **kwargs)
    store, _token = SessionStore.create(code, IP, UA)

    assert store.code_problem() == expected


def test_code_problem_for_deleted_and_expired_codes(make_code) -> None:
    deleted, _plain = make_code()
    deleted.delete()
    invalidate_authz_cache(deleted.pk)
    store, _token = SessionStore.create(deleted, IP, UA)                # 先建会话再删除：会话随任务或请求结束
    assert store.code_problem() == REASON_CODE_DELETED                 # code_problem 实时判定

    expired, _plain = make_code(expire_at=minutes(-5))
    store, _token = SessionStore.create(expired, IP, UA)
    assert store.code_problem() == REASON_CODE_EXPIRED


def test_exhausted_or_not_started_codes_do_not_end_sessions(make_code) -> None:
    exhausted, _plain = make_code(max_usage=1, usage_count=1)
    store, _token = SessionStore.create(exhausted, IP, UA)
    assert store.code_problem() is None                                # 使用次数只拒绝新的验证

    not_started, _plain = make_code(start_at=minutes(60))
    store, _token = SessionStore.create(not_started, IP, UA)
    assert store.code_problem() is None                                # 未到开始时间同样不结束会话


def test_record_activity_revokes_session_of_disabled_code(make_code) -> None:
    code, _plain = make_code(session_duration_minutes=DURATION)
    store, token = SessionStore.create(code, IP, UA)

    code.status = 2
    code.save(update_fields=["status"])
    invalidate_authz_cache(code.pk)

    assert store.record_activity() is False                            # 下一次活动发现授权码失效
    row = AuthSession.objects.get(pk=store.id)
    assert (row.status, row.end_reason) == ("revoked", REASON_CODE_DISABLED)
    assert SessionStore.load(token) is None


# ------------------------------------------------------------------ 结束与吊销
def test_close_and_double_close(make_code) -> None:
    code, _plain = make_code()
    store, token = SessionStore.create(code, IP, UA)
    backdate(store, 120)                                               # 模拟会话已经运行了一段时间

    assert store.close("ended", REASON_LOGOUT) is True
    row = AuthSession.objects.get(pk=store.id)
    assert (row.status, row.end_reason) == ("ended", REASON_LOGOUT)
    assert row.ended_at is not None and row.expires_at == store.expires_at          # 结束时补齐过期时间
    assert SessionStore.load(token) is None
    assert store.close("ended", REASON_LOGOUT) is False                # 已经不是在线会话


def test_revoke_helpers(make_code) -> None:
    code, _plain = make_code()
    first, _t1 = SessionStore.create(code, "10.0.0.1", UA)
    second, _t2 = SessionStore.create(code, "10.0.0.2", UA)

    assert revoke_session(first.id) is True                            # 强制下线单个会话（AUTH-027）
    assert AuthSession.objects.get(pk=first.id).end_reason == "REVOKED_BY_ADMIN"
    assert revoke_session(first.id) is False                           # 已经下线的返回 False
    assert revoke_session(999999) is False

    assert revoke_code_sessions(code.pk, REASON_CODE_DISABLED) == 1    # 批量下线：只剩第二个
    assert AuthSession.objects.get(pk=second.id).end_reason == REASON_CODE_DISABLED


def test_online_session_count(make_code) -> None:
    code, _plain = make_code()
    first, _t1 = SessionStore.create(code, "10.0.0.1", UA)
    second, _t2 = SessionStore.create(code, "10.0.0.2", UA)
    assert online_session_count(code.pk) == 2                          # 统计 active 且未过期

    AuthSession.objects.filter(pk=second.id).update(expires_at=timezone.now() - timedelta(seconds=1))
    assert online_session_count(code.pk) == 1                          # 过期的不算
    assert online_session_count(code.pk, exclude_id=first.id) == 0     # 排除自己（重新验证场景）
    assert online_session_count(999999) == 0
