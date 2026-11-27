"""健康检查的调度：beat 每 10 秒投递一次 health_tick，是否真的派发由 health.check_interval_seconds 决定。"""
from __future__ import annotations

from datetime import datetime, timedelta

from apps.application.models import Application
from apps.monitor.models import HealthCheck
from apps.monitor.services import health
from apps.monitor.tasks import check_app_health, dispatch_health_checks, health_tick
from apps.proxy.models import ProxyRule
from common.cache import Keys

T0 = datetime(2026, 11, 26, 10, 0, 0)
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class MemoryCache:
    """Redis 的替身：只用一个字典。"""

    def __init__(self) -> None:
        self.data: dict[str, object] = {}

    def get(self, key, default=None, **kwargs):
        return self.data.get(key, default)

    def set(self, key, value, ttl, **kwargs):
        self.data[key] = value
        return True

    def delete(self, *keys, **kwargs):
        for key in keys:
            self.data.pop(key, None)


def use_memory_cache(monkeypatch, interval: int) -> MemoryCache:
    store = MemoryCache()
    monkeypatch.setattr(health, "get_config", lambda key, default=None: interval)
    monkeypatch.setattr(health.cache, "get", store.get)
    monkeypatch.setattr(health.cache, "set", store.set)
    monkeypatch.setattr(health.cache, "delete", store.delete)
    return store


# ------------------------------------------------------------------ 何时派发
def test_dispatches_immediately_when_there_is_no_history(monkeypatch):
    use_memory_cache(monkeypatch, 60)
    assert health.due_for_dispatch(now=T0) is True                      # 第一次运行、键被淘汰：宁可多检查一次


def test_tick_respects_the_interval(monkeypatch):
    use_memory_cache(monkeypatch, 60)
    health.mark_dispatched(now=T0)
    assert health.due_for_dispatch(now=T0) is False
    assert health.due_for_dispatch(now=T0 + timedelta(seconds=10)) is False     # beat 的下一个 tick（10 秒）：不派发
    assert health.due_for_dispatch(now=T0 + timedelta(seconds=59)) is False
    assert health.due_for_dispatch(now=T0 + timedelta(seconds=60)) is True      # 到了间隔：派发
    health.mark_dispatched(now=T0 + timedelta(seconds=60))
    assert health.due_for_dispatch(now=T0 + timedelta(seconds=100)) is False


def test_interval_change_takes_effect_from_the_next_tick(monkeypatch):
    use_memory_cache(monkeypatch, 300)
    health.mark_dispatched(now=T0)
    assert health.due_for_dispatch(now=T0 + timedelta(seconds=60)) is False
    assert health.due_for_dispatch(now=T0 + timedelta(seconds=300)) is True


def test_evicted_timestamp_means_dispatch_now(monkeypatch):
    store = use_memory_cache(monkeypatch, 60)
    health.mark_dispatched(now=T0)
    store.data.clear()                                                   # Redis 淘汰了这个键
    assert health.due_for_dispatch(now=T0 + timedelta(seconds=5)) is True


def test_corrupt_or_future_timestamp_does_not_block_dispatch(monkeypatch):
    store = use_memory_cache(monkeypatch, 60)
    store.data[Keys.HEALTH_LAST_DISPATCH] = "not a time"
    assert health.due_for_dispatch(now=T0) is True
    store.data[Keys.HEALTH_LAST_DISPATCH] = (T0 + timedelta(hours=2)).strftime(TIME_FORMAT)   # 时钟被往回拨过
    assert health.due_for_dispatch(now=T0) is True


def test_interval_has_a_floor(monkeypatch):
    monkeypatch.setattr(health, "get_config", lambda key, default=None: 0)
    assert health._interval() == health.MIN_INTERVAL                    # 检查间隔的下限是 10 秒
    assert health._timeout() == 1.0 and health._threshold() == 1        # 其余两个参数的下限是 1
    monkeypatch.setattr(health, "get_config", lambda key, default=None: "abc")
    assert (health._timeout(), health._threshold()) == (5.0, 2)         # 取值不是数字：回落到默认值


# ------------------------------------------------------------------ 三级任务
def make_sources(monkeypatch, *, health_enabled: bool = True) -> Application:
    """一个启用、带主规则的应用；取数据的三个入口换成替身，不依赖别组的服务。"""
    app = Application.objects.create(code="DATA_SYS", name="数据管理系统", health_enabled=health_enabled)
    rule = ProxyRule.objects.create(
        name="主规则", application=app, access_path="/data", is_primary=True, target_scheme="http",
        target_host="10.0.0.11", target_port=8081, target_path="/", path_mode="strip",
    )
    monkeypatch.setattr(health, "load_active_apps", lambda: [app])
    monkeypatch.setattr(health, "load_app", lambda app_id: app if app_id == app.pk else None)
    monkeypatch.setattr(health, "primary_rules", lambda targets: {app.pk: rule})
    return app


def test_tick_enqueues_the_dispatch_task_only_when_due(db, monkeypatch):
    store = use_memory_cache(monkeypatch, 60)
    make_sources(monkeypatch)
    sent = []
    monkeypatch.setattr(dispatch_health_checks, "apply_async", lambda **kwargs: sent.append(kwargs))
    monkeypatch.setattr(check_app_health, "apply_async", lambda **kwargs: sent.append(kwargs))

    assert health_tick() is True                                         # 没有历史：派发
    assert Keys.HEALTH_LAST_DISPATCH in store.data
    assert health_tick() is False                                        # 下一个 tick：还没到间隔
    store.data[Keys.HEALTH_LAST_DISPATCH] = (datetime.now() - timedelta(seconds=61)).strftime(TIME_FORMAT)
    assert health_tick() is True and len(sent) == 2                      # 派发任务本身不带 queue 参数：走 default 队列
    assert all(kwargs == {} for kwargs in sent)


def test_dispatch_fans_out_one_check_per_app_on_the_io_queue(db, monkeypatch):
    store = use_memory_cache(monkeypatch, 60)
    app = make_sources(monkeypatch)
    sent = []
    monkeypatch.setattr(check_app_health, "apply_async", lambda **kwargs: sent.append(kwargs))

    assert dispatch_health_checks() == {"dispatched": 1}
    assert sent == [{"args": [app.pk], "queue": "io"}]
    assert Keys.HEALTH_CHECKING.format(app_id=app.pk) in store.data      # 派发时写入"检查中"标记


def test_dispatch_skips_apps_that_opted_out(db, monkeypatch):
    use_memory_cache(monkeypatch, 60)
    make_sources(monkeypatch, health_enabled=False)
    sent = []
    monkeypatch.setattr(check_app_health, "apply_async", lambda **kwargs: sent.append(kwargs))
    assert dispatch_health_checks() == {"dispatched": 0} and sent == []


def test_check_task_probes_and_clears_the_marker(db, monkeypatch):
    store = use_memory_cache(monkeypatch, 60)
    app = make_sources(monkeypatch)
    store.data[Keys.HEALTH_CHECKING.format(app_id=app.pk)] = 1
    probes = []

    def fake_probe(url: str, *, timeout: float) -> health.ProbeResult:
        probes.append(url)
        return health.ProbeResult("healthy", 200, 3, None, datetime(2026, 11, 26, 10, 0, 1))

    monkeypatch.setattr(health, "probe", fake_probe)
    assert check_app_health(app.pk) == {
        "status": "healthy", "http_status": 200, "latency_ms": 3, "error": None, "checked_at": "2026-11-26 10:00:01",
    }
    assert probes == ["http://10.0.0.11:8081/"]
    assert HealthCheck.objects.filter(application_id=app.pk).count() == 1
    assert Keys.HEALTH_CHECKING.format(app_id=app.pk) not in store.data    # 结果落库后标记清除


def test_check_task_skips_apps_that_opted_out_or_are_gone(db, monkeypatch):
    store = use_memory_cache(monkeypatch, 60)
    make_sources(monkeypatch, health_enabled=False)
    store.data[Keys.HEALTH_CHECKING.format(app_id=7)] = 1
    assert check_app_health(7) is None                                   # 关闭了健康检查：什么都不做
    assert Keys.HEALTH_CHECKING.format(app_id=7) not in store.data
    assert check_app_health(999999) is None and HealthCheck.objects.count() == 0
