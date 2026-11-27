"""代理规则测试的数据工厂。

目标一律用 10.0.0.x 的 IP 字面量：字段校验对 IP 字面量不做域名解析，测试不会发起任何真实网络请求。
需要绕过校验的场景（构造历史脏数据、停用规则占住路径等）直接建模型对象；走完整校验的场景调用 create_rule。
行 id 在用例之间会复用（测试库按用例回滚），所以路径都带进程内自增序号，避免撞唯一索引。
"""
import itertools
from collections.abc import Callable

import pytest

from apps.application.models import Application
from apps.proxy.models import ProxyRule

_counters = {name: itertools.count(1) for name in ("app", "rule")}


@pytest.fixture
def make_app(db) -> Callable[..., Application]:
    """建一个应用（默认启用）。"""

    def _make(code: str | None = None, name: str | None = None, **kwargs) -> Application:
        number = next(_counters["app"])
        return Application.objects.create(
            code=code or f"APP{number}", name=name or f"应用{number}", **kwargs,
        )

    return _make


@pytest.fixture
def make_rule(db) -> Callable[..., ProxyRule]:
    """建一条规则（默认启用、主规则、目标 10.0.0.x）。直接建模型对象，不做校验。"""

    def _make(application: Application, access_path: str | None = None, *, is_active: bool = True,
             is_primary: bool = True, config_status: str | None = None, **kwargs) -> ProxyRule:
        number = next(_counters["rule"])
        defaults = {
            "name": f"规则{number}", "target_scheme": "http", "target_host": f"10.0.0.{20 + number}",
            "target_port": 9000 + number,
            "config_status": config_status or ("pending" if is_active else "disabled"),
        }
        defaults.update(kwargs)
        return ProxyRule.objects.create(
            application=application, access_path=access_path or f"/app{number}",
            is_active=is_active, is_primary=is_primary, **defaults,
        )

    return _make
