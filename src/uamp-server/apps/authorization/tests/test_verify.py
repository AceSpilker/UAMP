"""授权码验证（服务层）：逐项判定与错误码、使用记录、会话创建、使用次数与并发上限、失败限流。

直接调用服务函数，不启动 HTTP。每次验证（无论成败）都要写一条使用记录。
"""
from datetime import timedelta

import pytest

from apps.authorization.models import AuthCodeUsage
from apps.authorization.services import verify
from apps.authorization.services.code import display, generate, hash_code, normalize
from apps.permission.models import AuthSession
from apps.permission.services.session import SessionStore, hash_token
from common import cache
from common.cache import Keys
from common.exceptions.errors import BizError
from common.throttling import verify_throttle

from .conftest import IP, UA, minutes

pytestmark = pytest.mark.django_db

FAIL_KEY = Keys.THROTTLE_FAIL.format(scope="verify", ident=IP)
DURATION = 120                                   # 会话时长（分钟）


def attempt(raw: str, ip: str = IP, ua: str = UA, **kwargs) -> object:
    """调用验证服务：成功返回 (会话记录, 令牌)，失败返回业务错误。"""
    try:
        return verify(raw, ip, UA, **kwargs)
    except BizError as exc:
        return exc


def error_of(result: object) -> BizError:
    assert isinstance(result, BizError), result
    return result


def only_usage() -> AuthCodeUsage:
    return AuthCodeUsage.objects.get()


# ------------------------------------------------------------------ 成功
def test_success_creates_session_and_increments_usage(make_code, app_with_rule) -> None:
    code, plain = make_code(apps=[app_with_rule], name="合作伙伴-A", session_duration_minutes=DURATION)

    session, token = verify(plain, IP, UA)

    code.refresh_from_db()
    assert code.usage_count == 1
    assert AuthSession.objects.filter(pk=session.pk, status="active", code_id=code.pk).exists()
    assert session.token_hash == hash_token(token) and token not in session.token_hash       # 库里只有摘要
    assert session.duration_minutes == DURATION
    assert session.expires_at - session.last_seen_at == timedelta(minutes=DURATION)
    assert session.ip == IP and session.device.startswith("Chrome")

    record = only_usage()
    assert (record.result, record.reason, record.session_id, record.code_id, record.ip) == (
        "success", None, session.pk, code.pk, IP,
    )


def test_input_format_is_normalized(make_code, app_with_rule) -> None:
    """小写、不带分隔符、首尾空格、空格 / 下划线分隔都能通过（AUTH-002）。"""
    code, plain = make_code(apps=[app_with_rule])
    shown = display(plain, "generated")
    for variant in (plain.lower(), shown, shown.replace("-", " "), shown.replace("-", "_"), f"  {shown}\t"):
        session, _token = verify(variant, IP, UA)
        assert session.code_id == code.pk
    code.refresh_from_db()
    assert code.usage_count == 5


def test_custom_code_uses_the_same_path(make_code, app_with_rule) -> None:
    code, _plain = make_code(apps=[app_with_rule], kind="custom", plain="TEAM2026")
    for variant in ("team2026", "TEAM-2026", "Team 2026"):
        session, _token = verify(variant, IP, UA)
        assert session.code_id == code.pk
    assert AuthCodeUsage.objects.filter(code=code, result="success").count() == 3


def test_session_expiry_is_capped_by_code_expiry(make_code, app_with_rule) -> None:
    expire_at = minutes(3)
    _code, plain = make_code(apps=[app_with_rule], expire_at=expire_at, session_duration_minutes=7 * 24 * 60)

    session, _token = verify(plain, IP, UA)

    assert session.expires_at == expire_at                        # 不超过授权码的结束时间（AUTH-023）
    assert session.duration_minutes == 7 * 24 * 60                # 会话时长仍然按授权码的设置记在会话上


# ------------------------------------------------------------------ 格式与存在
def test_unknown_code_leaves_only_a_hint(make_app, make_rule) -> None:
    app = make_app()
    make_rule(app)
    raw = generate("UAMP")                                        # 格式正确，但没有签发过

    error = error_of(attempt(raw))

    assert error.code == 20001 and error.http_status == 401
    record = only_usage()
    assert record.code_id is None and record.result == "failed" and record.reason == "20001"
    assert record.code_hint == normalize(raw)[:5] and len(record.code_hint) == 5  # 只保留规范化输入的前 5 位
    assert raw not in record.code_hint


@pytest.mark.parametrize("raw", ["", "ABC", "TEAM-2026!", "A" * 40, "ABCDEFGH", "中文授权码"])
def test_malformed_input_is_indistinguishable_from_unknown(raw: str) -> None:
    """格式非法与不存在返回完全相同的错误码与提示（AUTH-004）。"""
    error = error_of(attempt(raw))

    assert (error.code, error.message) == (20001, BizError(20001).message)
    record = only_usage()
    assert record.code_id is None and record.reason == "20001"


# ------------------------------------------------------------------ 逐项判定
def test_disabled_code(make_code, app_with_rule) -> None:
    code, plain = make_code(apps=[app_with_rule], status=2)

    error = error_of(attempt(plain))

    assert error.code == 20002
    record = only_usage()
    assert (record.code_id, record.reason) == (code.pk, "20002")
    assert not AuthSession.objects.exists()


def test_pending_code(make_code, app_with_rule) -> None:
    code, plain = make_code(apps=[app_with_rule], status=0)      # 生成后未启用

    error = error_of(attempt(plain))

    assert error.code == 20005
    assert (only_usage().code_id, only_usage().reason) == (code.pk, "20005")


def test_not_started_code_tells_the_start_time(make_code, app_with_rule) -> None:
    start_at = minutes(60)
    code, plain = make_code(apps=[app_with_rule], start_at=start_at)

    error = error_of(attempt(plain))

    assert error.code == 20004
    started_at = start_at.strftime("%Y-%m-%d %H:%M:%S")
    assert error.data == {"detail": f"开始时间：{started_at}"}
    assert started_at in error.message                              # 提示里包含开始时间（AUTH-007）
    assert code.start_at == start_at


def test_expired_code(make_code, app_with_rule) -> None:
    code, plain = make_code(apps=[app_with_rule], expire_at=minutes(-1))

    error = error_of(attempt(plain))

    assert error.code == 20003
    assert (only_usage().code_id, only_usage().reason) == (code.pk, "20003")


def test_usage_limit_keeps_existing_sessions(make_code, app_with_rule) -> None:
    code, plain = make_code(apps=[app_with_rule], max_usage=2)

    first, _first_token = verify(plain, "10.0.0.1", UA)
    second, _second_token = verify(plain, "10.0.0.2", UA)
    error = error_of(attempt(plain, "10.0.0.3", UA))

    assert error.code == 20006                                      # 第三次被拒绝（AUTH-009）
    code.refresh_from_db()
    assert code.usage_count == 2                                    # 失败的验证不增加使用次数
    for session in (first, second):
        AuthSession.objects.get(pk=session.pk, status="active")    # 已建立的会话不受影响，仍然有效


def test_concurrent_sessions_limit(make_code, app_with_rule) -> None:
    _code, plain = make_code(apps=[app_with_rule], max_concurrent_sessions=1)

    first, _token = verify(plain, "10.0.0.1", UA)                   # 浏览器 1
    denied = error_of(attempt(plain, "10.0.0.2", UA))               # 浏览器 2（没有 Cookie）
    assert denied.code == 20007
    AuthSession.objects.get(pk=first.pk, status="active")           # 浏览器 1 的会话不受影响

    AuthSession.objects.filter(pk=first.pk).update(status="ended")  # 浏览器 1 退出
    third, _token = verify(plain, "10.0.0.2", UA)
    assert third.pk != first.pk                                     # 浏览器 2 验证成功（AUTH-010）


def test_expired_sessions_do_not_count_toward_the_limit(make_code, app_with_rule) -> None:
    _code, plain = make_code(apps=[app_with_rule], max_concurrent_sessions=1)
    first, _token = verify(plain, IP, UA)
    assert error_of(attempt(plain, "10.0.0.2", UA)).code == 20007

    AuthSession.objects.filter(pk=first.pk).update(expires_at=minutes(-1))     # 会话超时
    second, _token = verify(plain, "10.0.0.2", UA)                 # 统计的是"active 且未过期"的会话
    assert second.pk != first.pk


def test_same_browser_can_verify_again(make_code, app_with_rule) -> None:
    """同一浏览器重新验证时排除自己的旧会话，否则并发上限为 1 的授权码无法重新验证。"""
    _code, plain = make_code(apps=[app_with_rule], max_concurrent_sessions=1)
    first, _token = verify(plain, IP, UA)

    second, _token = verify(plain, IP, UA, exclude_session_id=first.pk)

    assert second.pk != first.pk


def test_code_without_accessible_app(make_code, make_app, app_with_rule) -> None:
    _empty, empty_plain = make_code(apps=[])                        # 没有分配任何应用
    assert error_of(attempt(empty_plain)).code == 20008

    disabled_app = make_app(is_active=False)
    _code, plain = make_code(apps=[disabled_app])                   # 只分配了已停用的应用
    assert error_of(attempt(plain)).code == 20008                   # AUTH-011

    _good, good_plain = make_code(apps=[app_with_rule])
    verify(good_plain, IP, UA)                                      # 至少一个启用中的应用即可
    assert AuthSession.objects.count() == 1


def test_judgement_order(make_code, app_with_rule) -> None:
    """同时满足多个失败条件时按固定顺序只返回第一个（AUTH-012）。"""
    _a, a_plain = make_code(apps=[app_with_rule], status=2, expire_at=minutes(-1))          # 已禁用且已过期
    assert error_of(attempt(a_plain)).code == 20002

    _b, b_plain = make_code(apps=[app_with_rule], status=0, start_at=minutes(60))           # 待启用且未生效
    assert error_of(attempt(b_plain)).code == 20005

    _c, c_plain = make_code(apps=[], status=0, expire_at=minutes(-1), max_usage=1, usage_count=1)
    assert error_of(attempt(c_plain)).code == 20005                                          # 待启用先于过期、使用次数

    _d, d_plain = make_code(apps=[], expire_at=minutes(-1), max_usage=1, usage_count=1)
    assert error_of(attempt(d_plain)).code == 20003                                 # 过期先于使用次数与应用范围

    _e, e_plain = make_code(apps=[], max_usage=1, usage_count=1)
    assert error_of(attempt(e_plain)).code == 20006                                          # 使用次数先于应用范围

    _f, f_plain = make_code(apps=[])
    assert error_of(attempt(f_plain)).code == 20008                                 # 没有失败条件时最后看应用范围
    reasons = [row.reason for row in AuthCodeUsage.objects.order_by("id")]
    assert reasons == ["20002", "20005", "20005", "20003", "20006", "20008"]


def test_concurrent_limit_is_checked_before_app_scope(make_code) -> None:
    """并发会话数已满且没有可访问的应用时，先报并发上限（20007），而不是 20008。"""
    code, plain = make_code(apps=[], max_concurrent_sessions=1)
    SessionStore.create(code, IP, UA)                          # 直接造一个在线会话

    assert error_of(attempt(plain, "10.0.0.2")).code == 20007


# ------------------------------------------------------------------ 失败限流
def test_locked_ip_is_rejected_even_with_a_valid_code(make_code, app_with_rule) -> None:
    _code, plain = make_code(apps=[app_with_rule])
    verify_throttle.fail(IP, limit=1, window_seconds=60, lock_seconds=60)        # 把这个 IP 置为锁定

    error = error_of(attempt(plain))

    assert error.code == 20009 and error.http_status == 429
    assert not AuthCodeUsage.objects.exists()                        # 被限流拒绝的请求没有进入验证，不写使用记录
    assert not AuthSession.objects.exists()


def test_ten_failures_lock_the_ip(make_code, app_with_rule) -> None:
    _code, plain = make_code(apps=[app_with_rule])
    for _ in range(10):                                              # 默认：5 分钟内失败 10 次
        assert error_of(attempt(generate("UAMP"))).code == 20001

    error = error_of(attempt(plain))                                 # 第 11 次输入正确的授权码也被拒绝（AUTH-013）
    assert error.code == 20009
    assert AuthCodeUsage.objects.filter(result="failed").count() == 10
    verify(plain, "10.0.0.9", UA)                                    # 别的 IP 不受影响


def test_success_clears_failure_count(make_code, app_with_rule) -> None:
    _code, plain = make_code(apps=[app_with_rule])
    error_of(attempt(generate("UAMP")))
    assert cache.get(FAIL_KEY) == 1

    verify(plain, IP, UA)                                            # 期间成功验证过一次，失败计数被清零

    assert cache.get(FAIL_KEY) is None


def test_failures_of_existing_codes_do_not_count_toward_the_lock(make_code, app_with_rule) -> None:
    """已禁用、已过期等授权码的失败不计入限流：用户应看到明确提示，而不是"验证失败次数过多"。"""
    _code, plain = make_code(apps=[app_with_rule], status=2)
    for _ in range(15):
        assert error_of(attempt(plain)).code == 20002
    assert cache.get(FAIL_KEY) is None


def test_failure_record_is_written_after_rollback(make_code, app_with_rule) -> None:
    """事务回滚之后补写失败记录：使用次数与会话都没有写入。"""
    code, plain = make_code(apps=[app_with_rule], expire_at=minutes(-1))

    error_of(attempt(plain))

    code.refresh_from_db()
    assert code.usage_count == 0 and not AuthSession.objects.exists()
    record = only_usage()
    assert (record.code_id, record.code_hint) == (code.pk, code.code_hint)
    assert (record.result, record.reason) == ("failed", "20003")


def test_stored_code_hash_matches_plaintext(make_code, app_with_rule) -> None:
    """库里只有 64 位十六进制的摘要与掩码，查不到明文（AUTH-017）。"""
    code, plain = make_code(apps=[app_with_rule])

    assert code.code_hash == hash_code(plain)
    assert len(code.code_hash) == 64 and int(code.code_hash, 16) >= 0
    assert plain not in code.code_hash and code.code_hint != plain
    verify(plain, IP, UA)
    session = AuthSession.objects.get()
    assert plain not in session.token_hash
