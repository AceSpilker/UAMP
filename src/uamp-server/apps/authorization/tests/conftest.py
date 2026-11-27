"""授权码测试的数据工厂（本组四个 app 的测试共用）。

应用、代理规则属于别的组：测试里直接建模型对象，只造数据、不调用它们的服务。授权码由工厂生成并返回
(记录, 明文)，明文只在测试里使用。行 id 在用例之间会被复用（测试库按用例回滚），所以工厂生成的编码
都带进程内自增的序号，保证唯一约束在同一个进程里不会被撞到。
"""
import itertools
import random
from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from django.utils import timezone

from apps.application.models import Application
from apps.authorization.models import KIND_CUSTOM, KIND_GENERATED, STATUS_ACTIVE, AuthCode, AuthCodeApplication
from apps.authorization.services.code import code_hint, custom_problem, generate, hash_code, normalize
from apps.proxy.models import ProxyRule

_counters = {name: itertools.count(1) for name in ("app", "rule", "code")}
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/131.0.0.0 Safari/537.36")
IP = "10.0.0.8"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def minutes(count: float) -> datetime:
    """当前时间之后 count 分钟（北京时间）。"""
    return timezone.now() + timedelta(minutes=count)


def unique_custom_code(prefix: str = "TEAM") -> str:
    """一个本次运行未被占用的自定义授权码。

    pytest 的 --reuse-db 会在多次运行之间保留测试库，而自定义授权码的摘要"已逻辑删除的也算占用"，
    所以固定取值（如 TEAM2026）会撞上一次运行残留的行（20015）。这里随机 + 查库挑一个空闲值，
    规则校验与 validate_custom 相同。
    """
    from apps.authorization.models import AuthCode

    while True:
        candidate = f"{prefix}{random.randrange(10000):04d}"
        if custom_problem(candidate) is not None:
            continue                     # 随机值不满足复杂度规则（如 0000、0123）：换一个
        taken = AuthCode.all_objects.filter(code_hash=hash_code(candidate)).exists()
        if not taken:
            return candidate


def fmt(value: datetime | None) -> str | None:
    return value.strftime(TIME_FORMAT) if value else None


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
            target_port=9000 + number,
            is_active=is_active,
            **kwargs,
        )

    return _make


@pytest.fixture
def make_code(db) -> Callable[..., tuple[AuthCode, str]]:
    """建一个授权码，返回 (记录, 明文)。默认系统生成、已启用、未分配应用；自定义授权码由调用方给出 plain。"""

    def _make(
        *, name: str | None = None, plain: str | None = None, kind: str = "generated", status: int = STATUS_ACTIVE,
        apps=(), prefix: str = "UAMP", **kwargs,
    ) -> tuple[AuthCode, str]:
        number = next(_counters["code"])
        if kind == "custom":
            value = normalize(plain or "")
            code_kind, hint, code_prefix = KIND_CUSTOM, code_hint(value, "custom"), None
        else:
            value = generate(prefix)
            code_kind, hint, code_prefix = KIND_GENERATED, code_hint(value, "generated"), normalize(prefix)
        code = AuthCode.objects.create(
            name=name or f"授权码{number}", code_hash=hash_code(value), code_kind=code_kind, code_hint=hint,
            prefix=code_prefix, status=status, **kwargs,
        )
        for app in apps:
            AuthCodeApplication.objects.create(code=code, application=app)
        return code, value

    return _make


@pytest.fixture
def team_code(db) -> str:
    """一个本次运行未被占用的自定义授权码明文（充当 TEAM2026 这类约定值）。"""
    return unique_custom_code()


@pytest.fixture
def app_with_rule(make_app, make_rule) -> Application:
    """一个启用中的应用与它的主规则（访问路径 /data）。"""
    app = make_app(code="DATA_SYS", name="数据管理系统")
    make_rule(app, "/data")
    return app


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
