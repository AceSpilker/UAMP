"""定时任务 authorization.expire_sessions（直接同步调用任务函数）：已过期的会话置为 expired，
已失效授权码的在线会话置为 revoked；重复执行是幂等的。"""
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.authorization.tasks import expire_sessions
from apps.permission.models import AuthSession
from apps.permission.services.session import SessionStore

from .conftest import IP, UA

pytestmark = pytest.mark.django_db


def test_expired_sessions_are_marked(make_code, app_with_rule) -> None:
    code, _plain = make_code(apps=[app_with_rule])
    SessionStore.create(code, IP, UA)
    SessionStore.create(code, "10.0.0.2", UA)
    AuthSession.objects.filter(code_id=code.pk).update(expires_at=timezone.now() - timedelta(minutes=1))
    other, _other_plain = make_code(apps=[app_with_rule])
    alive, _token = SessionStore.create(other, IP, UA)              # 仍然有效的会话不受影响

    assert expire_sessions() == {"expired": 2, "revoked": 0}

    assert sorted((row.status, row.end_reason) for row in AuthSession.objects.all()) == [
        ("active", None),
        ("expired", "EXPIRED"),
        ("expired", "EXPIRED"),
    ]
    assert expire_sessions() == {"expired": 0, "revoked": 0}        # 幂等：再跑一遍没有可处理的
    assert AuthSession.objects.get(pk=alive.id, status="active")


def test_sessions_of_invalid_codes_are_revoked(make_code, app_with_rule) -> None:
    disabled, _plain = make_code(apps=[app_with_rule], status=2)
    SessionStore.create(disabled, IP, UA)
    deleted, _plain = make_code(apps=[app_with_rule])
    SessionStore.create(deleted, IP, UA)
    deleted.delete()
    alive, _plain = make_code(apps=[app_with_rule])
    alive_session, _token = SessionStore.create(alive, IP, UA)

    assert expire_sessions() == {"expired": 0, "revoked": 2}

    by_reason = dict(AuthSession.objects.values_list("end_reason", "status"))
    assert by_reason == {"CODE_DISABLED": "revoked", "CODE_DELETED": "revoked", None: "active"}
    assert AuthSession.objects.get(pk=alive_session.id, status="active")
