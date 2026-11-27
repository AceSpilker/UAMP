"""分组与门户菜单管理测试的数据工厂。

分组编码与应用编码都有唯一约束；行 id 在用例之间会复用（测试库按用例回滚），
所以编码都带进程内自增的序号。
"""
import itertools
from collections.abc import Callable

import pytest

from apps.app_group.models import AppGroup
from apps.application.models import Application
from apps.proxy.models import ProxyRule

_counters = {name: itertools.count(1) for name in ("group", "app", "rule")}


@pytest.fixture
def make_group(db) -> Callable[..., AppGroup]:
    def _make(code: str | None = None, name: str | None = None, *, sort: int = 0, is_active: bool = True,
              is_builtin: bool = False, **kwargs) -> AppGroup:
        number = next(_counters["group"])
        return AppGroup.objects.create(
            code=code or f"GRP{number}", name=name or f"分组{number}", sort=sort, is_active=is_active,
            is_builtin=is_builtin, **kwargs,
        )

    return _make


@pytest.fixture
def make_app(db) -> Callable[..., Application]:
    def _make(code: str | None = None, name: str | None = None, **kwargs) -> Application:
        number = next(_counters["app"])
        return Application.objects.create(code=code or f"APP{number}", name=name or f"应用{number}", **kwargs)

    return _make


@pytest.fixture
def make_rule(db) -> Callable[..., ProxyRule]:
    def _make(application: Application, access_path: str | None = None, *, is_active: bool = True,
              is_primary: bool = True, **kwargs) -> ProxyRule:
        number = next(_counters["rule"])
        defaults = {
            "name": application.name, "target_scheme": "http", "target_host": f"10.0.0.{20 + number}",
            "target_port": 9000 + number, "config_status": "pending" if is_active else "disabled",
        }
        defaults.update(kwargs)
        return ProxyRule.objects.create(
            application=application, access_path=access_path or f"/app{number}",
            is_active=is_active, is_primary=is_primary, **defaults,
        )

    return _make
