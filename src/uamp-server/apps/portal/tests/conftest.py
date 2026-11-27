"""门户接口测试的数据工厂（与 permission 的工厂一致：应用、规则、授权码）。

应用、代理规则属于应用与代理发布组：测试里直接建模型对象，只造数据、不调用它们的服务。
"""
import itertools
from collections.abc import Callable
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.application.models import Application
from apps.authorization.models import STATUS_ACTIVE, AuthCode, AuthCodeApplication
from apps.authorization.services.code import code_hint, generate, hash_code, normalize
from apps.proxy.models import ProxyRule

IP = "10.0.0.8"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")

_counters = {name: itertools.count(1) for name in ("app", "rule", "code")}


def minutes(count: float):
    return timezone.now() + timedelta(minutes=count)


@pytest.fixture
def make_app(db) -> Callable[..., Application]:
    def _make(code: str | None = None, name: str | None = None, *, is_active: bool = True, show_in_portal: bool = True,
              **kwargs) -> Application:
        number = next(_counters["app"])
        return Application.objects.create(
            code=code or f"APP{number}",
            name=name or f"应用{number}",
            is_active=is_active,
            show_in_portal=show_in_portal,
            **kwargs,
        )

    return _make


@pytest.fixture
def make_rule(db) -> Callable[..., ProxyRule]:
    def _make(application: Application, access_path: str | None = None, *, is_active: bool = True,
              is_primary: bool = True, **kwargs) -> ProxyRule:
        number = next(_counters["rule"])
        return ProxyRule.objects.create(
            name=f"规则{number}",
            application=application,
            access_path=access_path or f"/app{number}",
            is_primary=is_primary,
            target_scheme="http",
            target_host="127.0.0.1",
            target_port=9200 + number,
            is_active=is_active,
            **kwargs,
        )

    return _make


@pytest.fixture
def make_code(db) -> Callable[..., tuple[AuthCode, str]]:
    def _make(*, name: str | None = None, plain: str | None = None, kind: str = "generated",
              status: int = STATUS_ACTIVE, apps=(), prefix: str = "UAMP", **kwargs) -> tuple[AuthCode, str]:
        number = next(_counters["code"])
        value = normalize(plain) if kind == "custom" and plain else generate(prefix)
        code = AuthCode.objects.create(
            name=name or f"授权码{number}", code_hash=hash_code(value),
            code_hint=code_hint(value, kind), status=status,
            prefix=None if kind == "custom" else normalize(prefix), **kwargs,
        )
        for app in apps:
            AuthCodeApplication.objects.create(code=code, application=app)
        return code, value

    return _make


@pytest.fixture(autouse=True)
def _pin_shared_caches_to_test_db(monkeypatch):
    """开发服务器与测试共用 NAS Redis：它会把 uamp:apps:active / uamp:config 用开发库（uamp_dev）
    的数据回填到共享键上，造成跨库串数据（读到开发库的应用 id / 系统参数）。测试期间把这两类读取
    钉在测试库上：启用应用直接查测试库，系统参数用目录默认值（需要改参数的用例自行 mock 服务层的
    get_config）。monkeypatch 只作用于本目录的用例，不影响其他环境。"""

    def _active_ids() -> set[int]:
        from apps.application.models import Application

        return set(Application.objects.filter(is_active=True).values_list("id", flat=True))

    from apps.system.services import config as system_config

    monkeypatch.setattr("apps.application.services.list_active_app_ids", _active_ids, raising=False)
    monkeypatch.setattr(system_config, "get_configs", lambda: dict(system_config.DEFAULTS))
    yield
