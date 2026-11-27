"""健康检查的测试：探测地址、状态判定、探测本身（假的传输层）、防抖、汇总排序与过期提示、告警、接口。"""
from __future__ import annotations

from datetime import datetime, timedelta
from types import SimpleNamespace

import httpx
import pytest
from django.utils import timezone

from apps.application.models import Application
from apps.monitor.models import HealthCheck
from apps.monitor.services import health
from apps.proxy.models import ProxyRule
from apps.system.services import set_configs
from common.cache import Keys
from common.exceptions.errors import NOT_FOUND, PARAM_INVALID, BizError
from conftest import api_url, login

INTERVAL = 60                              # health.check_interval_seconds 的默认值；过期线 = 三个间隔


def make_app(code: str = "DATA_SYS", **fields) -> Application:
    values = {"name": f"应用 {code}", "health_path": "/"}
    values.update(fields)
    return Application.objects.create(code=code, **values)


def make_rule(app: Application, access_path: str | None = None, **fields) -> ProxyRule:
    values = {
        "name": "主规则", "access_path": access_path or f"/{app.code.lower()}", "is_primary": True,
        "target_scheme": "http", "target_host": "10.0.0.11", "target_port": 8081, "target_path": "/",
        "path_mode": "strip",
    }
    values.update(fields)
    return ProxyRule.objects.create(application=app, **values)


def set_summary(app: Application, **fields) -> None:
    """把摘要写到应用表（QuerySet.update 不触发 save），随后回读：汇总读的是 Python 对象的属性，
    不回读的话对象还停在建行时的默认值。"""
    Application.objects.filter(pk=app.pk).update(**fields)
    app.refresh_from_db()


def stub_sources(
    monkeypatch, apps: list[Application], rules: dict[int, ProxyRule], *, checking=None, recent=None
) -> None:
    """用替身替换"从别组的服务取数据"的三个入口：应用列表、单个应用、主规则。"""
    by_id = {app.pk: app for app in apps}
    monkeypatch.setattr(health, "load_active_apps", lambda: list(apps))
    monkeypatch.setattr(health, "load_app", lambda app_id: by_id.get(app_id))
    monkeypatch.setattr(
        health, "primary_rules", lambda targets: {app.pk: rules[app.pk] for app in targets if app.pk in rules}
    )
    monkeypatch.setattr(health, "_checking_ids", lambda ids: set(checking or ()))
    if recent is not None:
        monkeypatch.setattr(health, "_recent_checks", lambda ids: dict(recent))


def target(**fields) -> SimpleNamespace:
    values = {
        "target_scheme": "http", "target_host": "10.0.0.11", "target_port": 8081, "path_mode": "strip",
        "access_path": "/data", "target_path": "/", "health_path": "/",
    }
    values.update(fields)
    return SimpleNamespace(**values)


def probe_with(handler, url: str = "http://app.test/health") -> health.ProbeResult:
    return health.probe(url, timeout=2, transport=httpx.MockTransport(handler))


def raising(exc: BaseException):
    def handler(request: httpx.Request) -> httpx.Response:
        raise exc

    return handler


# ------------------------------------------------------------------ 探测地址
@pytest.mark.parametrize(
    ("fields", "expected"),
    [
        ({}, "http://10.0.0.11:8081/"),                                                  # 剥离模式、目标路径为根
        ({"target_path": "/app/", "health_path": "/health"}, "http://10.0.0.11:8081/app/health"),
        ({"target_path": "/app/", "health_path": "health"}, "http://10.0.0.11:8081/app/health"),
        ({"path_mode": "keep", "access_path": "/analysis"}, "http://10.0.0.11:8081/analysis/"),     # 保留模式取访问路径
        ({"path_mode": "keep", "access_path": "/analysis", "target_path": "/ignored/", "health_path": "/api/health"},
         "http://10.0.0.11:8081/analysis/api/health"),
        ({"target_scheme": "https", "target_host": "[fd00::1]", "target_port": 8443}, "https://[fd00::1]:8443/"),
    ],
)
def test_probe_url_by_mode(fields, expected):
    assert health.probe_url(target(**fields)) == expected


@pytest.mark.parametrize(
    "bad",
    ["http://169.254.169.254/latest", "//evil.example/x", "///evil", "/../../../admin", "health?next=/#top"],
)
def test_probe_url_never_leaves_the_target(bad):
    """健康检查路径怎么写，探测地址都落在主规则的目标上。"""
    url = health.probe_url(target(health_path=bad))
    assert url.startswith("http://10.0.0.11:8081/")


def test_join_health_path():
    assert health.join_health_path("", "/") == "/"
    assert health.join_health_path("", None) == "/"
    assert health.join_health_path("/app", "/") == "/app/"
    assert health.join_health_path("/app", "/health") == "/app/health"
    assert health.join_health_path("", "/health") == "/health"


# ------------------------------------------------------------------ 状态判定
@pytest.mark.parametrize("status", [200, 201, 204, 206, 299, 301, 302, 303, 304, 307, 308, 399])
def test_2xx_and_3xx_are_healthy(status):
    assert health.is_healthy(status) is True


@pytest.mark.parametrize("status", [100, 199, 400, 401, 403, 404, 429, 499, 500, 502, 503, 504])
def test_4xx_and_5xx_are_unhealthy(status):
    assert health.is_healthy(status) is False


# ------------------------------------------------------------------ 探测（假的传输层）
def test_probe_reports_http_status():
    failed = probe_with(lambda request: httpx.Response(503, text="busy"))
    assert (failed.status, failed.http_status, failed.error) == ("unhealthy", 503, "HTTP 503")
    ok = probe_with(lambda request: httpx.Response(200))
    assert (ok.status, ok.http_status, ok.error) == ("healthy", 200, None)
    assert ok.latency_ms is not None and ok.latency_ms >= 0


def test_probe_sends_no_credentials():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers)
        return httpx.Response(200)

    probe_with(handler)
    assert "cookie" not in seen[0] and "authorization" not in seen[0]
    assert seen[0]["user-agent"] == health.USER_AGENT


def test_probe_follows_redirects_on_the_same_target():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(302, headers={"location": "/login/"}) if request.url.path == "/" else httpx.Response(200)

    result = probe_with(handler, "http://app.test/")
    assert (result.status, result.http_status) == ("healthy", 200)
    assert seen == ["http://app.test/", "http://app.test/login/"]


def test_probe_does_not_follow_redirects_to_another_host():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        return httpx.Response(302, headers={"location": "http://169.254.169.254/latest/meta-data/"})

    result = probe_with(handler, "http://app.test/")
    assert (result.status, result.http_status) == ("healthy", 302)      # 3xx 即视为正常，但没有去访问别的主机
    assert seen == ["http://app.test/"]


def test_probe_follows_at_most_three_redirects():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.url.path)
        return httpx.Response(302, headers={"location": f"/hop{len(seen)}/"})

    result = probe_with(handler, "http://app.test/")
    assert len(seen) == health.MAX_REDIRECTS + 1 and result.http_status == 302


def test_probe_connection_refused():
    def handler(request: httpx.Request) -> httpx.Response:
        try:
            raise ConnectionRefusedError(111, "Connection refused")
        except ConnectionRefusedError as cause:
            raise httpx.ConnectError("[Errno 111] Connection refused") from cause

    result = probe_with(handler)
    assert (result.status, result.http_status, result.error) == ("unhealthy", None, "连接被拒绝")


def test_probe_timeout():
    for exc in (httpx.ConnectTimeout("timed out"), httpx.ReadTimeout("timed out")):
        result = probe_with(raising(exc))
        assert (result.status, result.http_status, result.error) == ("unhealthy", None, "超时")


def test_probe_dns_failure():
    error = "Failed to resolve 'app.test': [Errno -2] Name or service not known"
    result = probe_with(raising(httpx.ConnectError(error)))
    assert result.error == "域名解析失败"


def test_probe_other_network_errors():
    assert probe_with(raising(httpx.ConnectError("All connection attempts failed"))).error == "连接失败"
    reset = httpx.RemoteProtocolError("Server disconnected without sending a response.")
    assert probe_with(raising(reset)).error == "连接中断"
    assert probe_with(raising(ValueError("invalid URL"))).error == "探测失败"


# ------------------------------------------------------------------ 防抖与摘要
def result(status: str, at: datetime, http_status: int | None = 200, error: str | None = None) -> health.ProbeResult:
    return health.ProbeResult(status, http_status, 12, error, at)


def test_debounce_marks_unhealthy_only_at_threshold(db):
    app = make_app()
    rule = make_rule(app)
    probes = []

    def failing(url: str, *, timeout: float) -> health.ProbeResult:
        probes.append(url)
        return result("unhealthy", timezone.now(), None, "连接被拒绝")

    health.run_check(app, rule, http_get=failing)
    app.refresh_from_db()
    assert (app.health_status, app.failed_count, app.last_error) == ("unknown", 1, "连接被拒绝")   # 未到阈值：状态不变
    health.run_check(app, rule, http_get=failing)
    app.refresh_from_db()
    assert (app.health_status, app.failed_count) == ("unhealthy", 2)                             # 连续第 2 次才标为异常
    assert HealthCheck.objects.filter(application_id=app.pk, status="unhealthy").count() == 2

    health.run_check(app, rule, http_get=lambda url, timeout: result("healthy", timezone.now()))
    app.refresh_from_db()
    assert (app.health_status, app.failed_count, app.last_error, app.last_http_status) == ("healthy", 0, None, 200)
    assert HealthCheck.objects.count() == 3
    assert probes == ["http://10.0.0.11:8081/"] * 2                                             # 探测的是主规则的目标


def test_threshold_one_marks_unhealthy_immediately(db):
    set_configs({"health.failure_threshold": 1})
    app = make_app()
    rule = make_rule(app)
    health.run_check(app, rule, http_get=lambda url, timeout: result("unhealthy", timezone.now(), 503, "HTTP 503"))
    app.refresh_from_db()
    assert (app.health_status, app.failed_count, app.last_http_status) == ("unhealthy", 1, 503)


def test_success_resets_failures_below_threshold(db):
    app = make_app()
    rule = make_rule(app)
    set_summary(app, health_status="unhealthy", failed_count=5, last_error="超时")
    health.run_check(app, rule, http_get=lambda url, timeout: result("healthy", timezone.now()))
    app.refresh_from_db()
    assert (app.health_status, app.failed_count, app.last_error) == ("healthy", 0, None)


def test_older_result_does_not_overwrite_a_newer_one(db):
    app = make_app()
    rule = make_rule(app)
    later = timezone.now()
    health.run_check(app, rule, http_get=lambda url, timeout: result("healthy", later))
    earlier = later - timedelta(minutes=5)
    health.run_check(app, rule, http_get=lambda url, timeout: result("unhealthy", earlier, None, "连接被拒绝"))
    app.refresh_from_db()
    assert (app.health_status, app.failed_count, app.last_check_at) == ("healthy", 0, later)
    assert HealthCheck.objects.count() == 1                                                           # 旧的那次不写记录


# ------------------------------------------------------------------ 汇总、排序、过期、告警
def test_summary_puts_unhealthy_first(db, monkeypatch):
    now = timezone.now()
    healthy, sick, fresh, new = make_app("OKAPP"), make_app("SICKAPP"), make_app("FRESHAPP"), make_app("NEWAPP")
    for app in (healthy, sick, fresh):
        state = "unhealthy" if app is sick else "healthy"
        set_summary(app, health_status=state, last_check_at=now - timedelta(seconds=30))
    rules = {app.pk: make_rule(app) for app in (healthy, sick, fresh)}      # NEWAPP 没有主规则：url 为空
    recent = {
        healthy.pk: [{"status": "healthy", "http_status": 200, "latency_ms": 8, "checked_at": "2026-11-26 09:41:12"}],
    }
    stub_sources(monkeypatch, [healthy, sick, fresh, new], rules, checking={fresh.pk}, recent=recent)

    data = health.build_apps_health(now=now)
    assert [item["app_code"] for item in data["apps"]] == ["SICKAPP", "FRESHAPP", "NEWAPP", "OKAPP"]
    assert data["summary"] == {"total": 4, "healthy": 1, "unhealthy": 1, "unknown": 1, "checking": 1}
    assert [item["url"] for item in data["apps"]] == ["/sickapp/", "/freshapp/", None, "/okapp/"]
    assert data["stale"] is False and data["generated_at"] == now.strftime("%Y-%m-%d %H:%M:%S")
    assert data["apps"][3]["recent"] == recent[healthy.pk]            # 最近 12 次检查随汇总一起给出
    assert data["apps"][2]["recent"] == []                            # 没有记录时为空数组


def test_stale_detection(db, monkeypatch):
    now = timezone.now()
    old, fresh, new, never, idle = (make_app(code) for code in ("OLDAPP", "FRESHAPP", "NEWAPP", "NEVERAPP", "IDLEAPP"))
    set_summary(old, health_status="healthy", last_check_at=now - timedelta(seconds=INTERVAL * 3 + 1))
    set_summary(fresh, health_status="healthy", last_check_at=now - timedelta(seconds=30))
    set_summary(new, created_at=now - timedelta(seconds=INTERVAL))                    # 刚创建还没有结果：未到三间隔
    set_summary(never, created_at=now - timedelta(seconds=INTERVAL * 5))              # 创建很久仍没结果：worker 没跑
    set_summary(idle, health_enabled=False, created_at=now - timedelta(days=30))      # 不参与检查：谈不上过期
    rules = {app.pk: make_rule(app) for app in (old, fresh, new, never)}
    stub_sources(monkeypatch, [old, fresh, new, never, idle], rules)

    data = health.build_apps_health(now=now)
    assert {item["app_code"]: item["stale"] for item in data["apps"]} == {
        "OLDAPP": True, "FRESHAPP": False, "NEWAPP": False, "NEVERAPP": True, "IDLEAPP": False,
    }
    assert data["stale"] is False                                                     # 仍有新鲜结果：整体不算过期


def test_all_stale_and_alerts(db, monkeypatch):
    now = timezone.now()
    sick, old, norule = make_app("SICKAPP"), make_app("OLDAPP"), make_app("NORULE")
    set_summary(
        sick, health_status="unhealthy", failed_count=3, last_error="连接被拒绝",
        last_check_at=now - timedelta(minutes=10),
    )
    set_summary(old, health_status="healthy", last_check_at=now - timedelta(minutes=10))
    rules = {sick.pk: make_rule(sick), old.pk: make_rule(old)}
    stub_sources(monkeypatch, [sick, old, norule], rules)
    data = health.build_apps_health(now=now)
    assert data["stale"] is True                                                      # 参与检查的应用全部过期
    monkeypatch.setattr(health, "apps_health", lambda force_refresh=False: data)

    alerts = health.collect_alerts()
    codes = [(alert["level"], alert["code"], alert["app_code"]) for alert in alerts]
    assert ("error", "app.unhealthy", "SICKAPP") in codes
    assert ("warning", "health.stale", None) in codes                                 # 全部过期：一条总的告警
    assert not [item for item in codes if item[1] == "health.stale" and item[2]]      # 不再逐个应用重复
    assert ("warning", "app.no_rule", "NORULE") in codes
    assert set(alerts[0]) == {"level", "code", "message", "app_code"}
    assert "连接被拒绝" in next(alert["message"] for alert in alerts if alert["code"] == "app.unhealthy")


def test_stale_single_app_is_reported_per_app(db, monkeypatch):
    now = timezone.now()
    old, fresh = make_app("OLDAPP"), make_app("FRESHAPP")
    set_summary(old, health_status="healthy", last_check_at=now - timedelta(minutes=10))
    set_summary(fresh, health_status="healthy", last_check_at=now)
    stub_sources(monkeypatch, [old, fresh], {old.pk: make_rule(old), fresh.pk: make_rule(fresh)})
    data = health.build_apps_health(now=now)
    monkeypatch.setattr(health, "apps_health", lambda force_refresh=False: data)
    assert data["stale"] is False
    assert [(a["code"], a["app_code"]) for a in health.collect_alerts()] == [("health.stale", "OLDAPP")]


def test_recent_checks_are_the_latest_twelve_newest_first(db):
    app, other = make_app(), make_app("OTHER")
    make_rule(app)
    base = timezone.now().replace(microsecond=0)
    rows = [
        HealthCheck(
            application=app, status="unhealthy" if index % 3 == 0 else "healthy",
            http_status=503 if index % 3 == 0 else 200, latency_ms=index, checked_at=base + timedelta(minutes=index),
        )
        for index in range(15)
    ]
    HealthCheck.objects.bulk_create(rows)
    HealthCheck.objects.create(application=other, status="healthy", http_status=200, latency_ms=1, checked_at=base)

    recent = health._recent_checks([app.pk, other.pk, 999999])
    assert [item["latency_ms"] for item in recent[app.pk]] == list(range(14, 2, -1))
    assert recent[app.pk][0] == {
        "status": "healthy", "http_status": 200, "latency_ms": 14,
        "checked_at": (base + timedelta(minutes=14)).strftime("%Y-%m-%d %H:%M:%S"),        # 最新的一条在 base+14 分钟
    }
    assert len(recent[other.pk]) == 1 and recent[999999] == []


def test_apps_health_uses_the_cache(db, monkeypatch):
    built = []
    store = {}

    def build(*, now=None):
        built.append(now)
        return {"generated_at": "2026-11-26 09:41:12", "stale": False, "summary": {"total": 0}, "apps": []}

    monkeypatch.setattr(health, "build_apps_health", build)
    monkeypatch.setattr(health.cache, "get", lambda key, default=None, **kwargs: store.get(key, default))
    monkeypatch.setattr(health.cache, "set", lambda key, value, ttl, **kwargs: store.__setitem__(key, value) or True)
    monkeypatch.setattr(health.cache, "delete", lambda *keys, **kwargs: None)

    assert health.apps_health()["apps"] == [] and len(built) == 1                        # 未命中：汇总一次并写缓存
    assert health.apps_health()["apps"] == [] and len(built) == 1                        # 命中缓存：不重新汇总
    assert health.apps_health(force_refresh=True)["apps"] == [] and len(built) == 2      # force_refresh 跳过缓存


# ------------------------------------------------------------------ 立即检查与接口
def test_check_app_now_runs_synchronously(db, monkeypatch):
    app = make_app()
    rule = make_rule(app)
    stub_sources(monkeypatch, [app], {app.pk: rule})
    probes = []

    def fake_probe(url: str, *, timeout: float) -> health.ProbeResult:
        probes.append(url)
        return result("unhealthy", datetime(2026, 11, 26, 9, 41, 12), None, "连接被拒绝")

    monkeypatch.setattr(health, "probe", fake_probe)
    checked = health.check_app_now(app.pk)
    assert probes == ["http://10.0.0.11:8081/"]
    assert checked == {
        "status": "unknown", "http_status": None, "latency_ms": 12, "error": "连接被拒绝",
        "checked_at": "2026-11-26 09:41:12",                            # 第一次失败未达到阈值：状态不变
    }
    assert HealthCheck.objects.count() == 1


def test_check_app_now_without_rule(db, monkeypatch):
    app = make_app()
    stub_sources(monkeypatch, [app], {})
    with pytest.raises(BizError) as caught:
        health.check_app_now(app.pk)
    assert caught.value.code == PARAM_INVALID
    with pytest.raises(BizError) as missing:
        health.check_app_now(999999)
    assert missing.value.code == NOT_FOUND


def test_health_api(admin_client, db, monkeypatch):
    app = make_app()
    rule = make_rule(app, access_path="/data")
    checked = timezone.now().replace(microsecond=0)
    set_summary(app, health_status="healthy", last_http_status=200, last_latency_ms=12, last_check_at=checked)
    HealthCheck.objects.create(application=app, status="healthy", http_status=200, latency_ms=12, checked_at=checked)
    HealthCheck.objects.create(
        application=app, status="unhealthy", http_status=503, latency_ms=900, error="HTTP 503",
        checked_at=checked - timedelta(minutes=1),
    )
    stub_sources(monkeypatch, [app], {app.pk: rule})

    resp = admin_client.get(api_url("monitor/apps/health/?force_refresh=true"))
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert set(data) == {"generated_at", "stale", "summary", "apps"}
    item = data["apps"][0]
    assert set(item) == {
        "application_id", "app_code", "name", "icon", "status", "last_check_at", "last_http_status", "last_latency_ms",
        "last_error", "failed_count", "url", "stale", "recent",
    }
    assert (item["app_code"], item["status"], item["url"], item["last_http_status"], item["stale"]) == (
        "DATA_SYS", "healthy", "/data/", 200, False,
    )
    assert [entry["status"] for entry in item["recent"]] == ["healthy", "unhealthy"]        # 新的在前
    assert item["last_check_at"] == checked.strftime("%Y-%m-%d %H:%M:%S")

    resp = admin_client.get(api_url(f"monitor/apps/{app.pk}/health-records/"), {"status": "unhealthy"})
    assert resp.status_code == 200
    body = resp.json()["data"]
    assert (body["total"], len(body["list"])) == (1, 1)
    record = body["list"][0]
    assert set(record) == {"id", "application_id", "status", "http_status", "latency_ms", "error", "checked_at"}
    assert (record["status"], record["http_status"], record["error"]) == ("unhealthy", 503, "HTTP 503")

    resp = admin_client.get(api_url(f"monitor/apps/{app.pk}/health-records/"), {"start_time": "2026-13-01 00:00:00"})
    assert (resp.status_code, resp.json()["code"]) == (400, 10001)
    resp = admin_client.get(api_url("monitor/apps/999999/health-records/"))
    assert (resp.status_code, resp.json()["code"]) == (404, 10002)


def test_health_api_needs_its_permission_point(make_admin, db):
    viewer = make_admin(permissions=["monitor:nginx:view"])
    client = login(viewer.username)
    resp = client.get(api_url("monitor/apps/health/?force_refresh=true"))
    assert (resp.status_code, resp.json()["code"]) == (403, 10006)


def test_dispatch_writes_a_checking_marker_per_app(db, monkeypatch):
    monkeypatch.setattr(health, "get_config", lambda key, default=None: 5)
    written = {}
    monkeypatch.setattr(health.cache, "set", lambda key, value, ttl, **kwargs: written.__setitem__(key, ttl) or True)
    first, second = make_app("ONEAPP"), make_app("TWOAPP")
    idle = make_app("IDLEAPP", health_enabled=False)
    stub_sources(monkeypatch, [first, second, idle], {})

    targets = health.dispatch_targets()
    assert [app.pk for app in targets] == [first.pk, second.pk]          # 关闭了健康检查的应用不派发
    health.mark_dispatching([app.pk for app in targets])
    assert set(written) == {Keys.HEALTH_CHECKING.format(app_id=first.pk), Keys.HEALTH_CHECKING.format(app_id=second.pk)}
    assert all(ttl >= 30 for ttl in written.values())
