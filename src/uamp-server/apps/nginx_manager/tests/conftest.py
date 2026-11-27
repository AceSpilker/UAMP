"""Nginx 配置管理测试的公共设施：假 Agent（httpx.MockTransport）、发布锁与探测开关、数据工厂。

测试不连真实的 Agent、Redis 与 Nginx：
- Agent 用 httpx.MockTransport 在内存里应答（与真 Agent 相同的 {ok, data} / {ok:false, error} 契约），
  经发布 / 校验 / 回滚服务的 client= 参数或 override_client() 注入；
- 发布锁（Redis）替换成空操作，"已有发布进行中"的用例单独换成一进入就抛 30008 的锁；
- 发布后的入口探测（PLATFORM_ORIGIN /healthz）关掉：测试环境没有 Nginx。

需要通过 Django 侧整体自检的片段内容必须使用本文件里的合法片段常量。
"""
import itertools
import json
from collections.abc import Callable
from contextlib import contextmanager

import httpx
import pytest

from apps.application.models import Application
from apps.nginx_manager.models import ConfigHistory
from apps.nginx_manager.services.agent_client import AgentClient, content_hash
from apps.proxy.models import ProxyRule

_counters = {name: itertools.count(1) for name in ("app", "rule", "history")}


# ---------------------------------------------------------------- 假 Agent
def ok_response(data: dict) -> httpx.Response:
    return httpx.Response(200, json={"ok": True, "data": data})


def error_response(status: int, code: str, message: str = "", detail: str | None = None,
                   steps: list | None = None) -> httpx.Response:
    error: dict = {"code": code, "message": message or code}
    if detail is not None:
        error["detail"] = detail
    if steps is not None:
        error["steps"] = steps
    return httpx.Response(status, json={"ok": False, "error": error})


def make_agent(routes: dict[str, httpx.Response] | None = None, *, fail: Exception | None = None):
    """假 Agent：按 "方法 路径"（小写）给出响应；收到未声明的调用直接让测试失败。返回 (客户端, 调用清单)。"""
    routes = routes or {}
    calls: list[tuple[str, str, dict]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        try:
            payload = json.loads(request.read().decode("utf-8") or "{}")
        except ValueError:
            payload = {}
        calls.append((request.method, request.url.path, payload))
        if fail is not None:
            raise fail
        key = f"{request.method} {request.url.path}".lower()
        response = routes.get(key)
        if response is None:
            raise AssertionError(f"假 Agent 收到了未声明的调用：{key}")
        return response

    return AgentClient(transport=httpx.MockTransport(handler)), calls


@pytest.fixture
def agent():
    """假 Agent 工厂：agent(routes) / agent(routes, fail=异常)。"""

    def _make(routes=None, *, fail=None):
        return make_agent(routes, fail=fail)

    return _make


# ---------------------------------------------------------------- 锁与探测开关
@pytest.fixture(autouse=True)
def _no_publish_lock(monkeypatch):
    """发布锁换成空操作：测试不连 Redis；需要 30008 的用例自己再换成 busy 锁。"""
    from apps.nginx_manager.services import publish

    @contextmanager
    def fake_lock():
        yield

    monkeypatch.setattr(publish, "publish_lock", fake_lock)


@pytest.fixture(autouse=True)
def _entry_probe_off(monkeypatch):
    from apps.nginx_manager.services import publish

    monkeypatch.setattr(publish, "ENTRY_PROBE", False)


@pytest.fixture
def busy_lock(monkeypatch):
    """一进入就抛 30008 的发布锁（模拟已有发布进行中）。"""
    from apps.nginx_manager.services import publish
    from common.exceptions.errors import PUBLISH_BUSY, BizError

    @contextmanager
    def locked():
        raise BizError(PUBLISH_BUSY) from None
        yield                                   # pragma: no cover

    monkeypatch.setattr(publish, "publish_lock", locked)


@pytest.fixture
def status_cache(monkeypatch):
    """进程内的状态缓存：验证 agent_status 的 10 秒缓存不需要 Redis。"""
    from apps.nginx_manager.services import status as status_module

    class FakeCache:
        def __init__(self):
            self.store = {}

        def get(self, key, default=None, **kwargs):
            return self.store.get(key, default)

        def set(self, key, value, ttl, **kwargs):
            self.store[key] = value
            return True

        def delete(self, *keys):
            for key in keys:
                self.store.pop(key, None)

    fake = FakeCache()
    monkeypatch.setattr(status_module, "cache", fake)
    return fake


# ---------------------------------------------------------------- 数据工厂
@pytest.fixture
def make_app(db) -> Callable[..., Application]:
    def _make(code: str | None = None, name: str | None = None, **kwargs) -> Application:
        number = next(_counters["app"])
        return Application.objects.create(code=code or f"APP{number}", name=name or f"应用{number}", **kwargs)

    return _make


@pytest.fixture
def make_rule(db) -> Callable[..., ProxyRule]:
    """启用中的待发布规则（目标为 10.0.0.x 的 IP 字面量），参与生成与指纹。"""

    def _make(application: Application, access_path: str | None = None, *, is_active: bool = True,
              **kwargs) -> ProxyRule:
        number = next(_counters["rule"])
        defaults = {
            "name": f"规则{number}", "target_scheme": "http", "target_host": f"10.0.0.{20 + number}",
            "target_port": 9000 + number, "config_status": "pending" if is_active else "disabled",
        }
        defaults.update(kwargs)
        return ProxyRule.objects.create(
            application=application, access_path=access_path or f"/app{number}",
            is_active=is_active, is_primary=True, **defaults,
        )

    return _make


@pytest.fixture
def make_history(db) -> Callable[..., ConfigHistory]:
    """一条配置历史。默认成功、非当前；内容用合法片段，可以直接通过 Django 侧的自检。"""

    def _make(**kwargs) -> ConfigHistory:
        number = kwargs.pop("version_no", next(_counters["history"]))
        content = kwargs.pop("content", FRAGMENT_A)
        defaults = {
            "content_hash": content_hash(content), "rules_hash": f"rules-{number}", "rule_count": 1,
            "status": "success", "is_current": False, "trigger_type": "manual",
        }
        defaults.update(kwargs)
        return ConfigHistory.objects.create(version_no=number, content=content, **defaults)

    return _make


# ---------------------------------------------------------------- 合法片段（能通过 Django 侧 assert_safe）
def _fragment(path: str, host: str, port: int, rule_id: int, name: str, app_code: str) -> str:
    return f"""# ======================================================================
# UAMP 自动生成，请勿手工修改
# 版本: 1 | 生成时间: 2026-11-25 21:30:00 | 规则数: 1
# 手工修改会在下次发布时被覆盖，并会在后台触发"配置漂移"告警
# ======================================================================

# 规则 #{rule_id} {name} | 应用: {app_code} | 模式: 剥离前缀
location ^~ {path}/ {{
    # 鉴权由站点配置（uamp-platform.conf）统一提供，本片段不含鉴权指令
    # 目标地址放在变量里：Nginx 在请求时解析，启动与校验都不依赖目标是否在线
    set $uamp_target "{host}:{port}";
    rewrite ^{path}/(.*)$ /$1 break;
    proxy_pass http://$uamp_target;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Host $http_host;
    proxy_set_header Cookie $uamp_upstream_cookie;
    proxy_set_header Connection "";
    proxy_connect_timeout 5s;
    proxy_read_timeout 60s;
    proxy_send_timeout 60s;
    proxy_cookie_path / "{path}/";
    access_log /var/log/uamp/uamp-access.json uamp_json;
}}
"""


FRAGMENT_A = _fragment("/data", "10.0.0.11", 8081, 1, "数据系统", "DATA_SYS")
FRAGMENT_B = _fragment("/task", "10.0.0.13", 8083, 3, "任务系统", "TASK_SYS")

# Agent 发布 / 回滚成功时的分步结果（与契约第 12 节一致）
AGENT_STEPS = [
    {"step": "validate", "ok": True, "ms": 180},
    {"step": "backup", "ok": True, "file": "20261125T133004Z-replaced-3ab1c9e0d27f.conf"},
    {"step": "install", "ok": True, "ms": 3},
    {"step": "reload", "ok": True, "ms": 9},
    {"step": "verify", "ok": True, "ms": 240},
]
