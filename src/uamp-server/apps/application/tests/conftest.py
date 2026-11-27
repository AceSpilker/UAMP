"""应用模块测试的数据工厂与公共开关。

保存应用后的联网动作（连通性预检、图标探测）在测试里一律关闭（RUN_SAVE_PROBES = False）：
目标地址都是不存在的内网 IP，真去连只会把用例拖慢；需要单独验证探测的用例在 test_icon_probe.py。
"""
import itertools
from collections.abc import Callable

import pytest

from apps.app_group.models import AppGroup
from apps.application.models import Application
from apps.proxy.models import ProxyRule

_counters = {name: itertools.count(1) for name in ("group", "app", "rule")}


@pytest.fixture(autouse=True)
def _no_save_probes(monkeypatch):
    """保存之后的预检与图标探测不做真实网络请求（服务在调用点读取这个开关）。"""
    from apps.application.services import apps as app_service

    monkeypatch.setattr(app_service, "RUN_SAVE_PROBES", False)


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
    """建一个应用（默认启用、显示在门户）。"""

    def _make(code: str | None = None, name: str | None = None, **kwargs) -> Application:
        number = next(_counters["app"])
        kwargs.setdefault("is_active", True)
        kwargs.setdefault("show_in_portal", True)
        return Application.objects.create(code=code or f"APP{number}", name=name or f"应用{number}", **kwargs)

    return _make


@pytest.fixture
def make_rule(db) -> Callable[..., ProxyRule]:
    """建一条规则（默认启用、主规则，目标为 10.0.0.x 的 IP 字面量）。"""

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
