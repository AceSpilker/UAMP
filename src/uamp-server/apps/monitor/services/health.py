"""应用健康检查：调度、探测、防抖、汇总与告警。

调度链：beat 每 10 秒投递 monitor.health_tick → 到了 health.check_interval_seconds 才投递
monitor.dispatch_health_checks → 为每个"启用且参与健康检查"的应用各投递一个 monitor.check_app_health
（io 队列）→ 探测目标服务、写一条 app_health_check、更新应用表上的健康摘要。任务都是幂等的：重复执行
只是多一条记录，worker 重启或任务超时不会造成重复汇总。

- 防抖：连续失败达到 health.failure_threshold 次才把应用标为异常，成功一次即恢复，避免网络抖动让状态反复跳变。
- "检查中"是 Redis 里的临时标记：派发时写入、结果返回后清除。标记被淘汰只是界面提前回到上一次的结果，
  检查本身不受影响。
- 结果超过"检查间隔 × 3"没有更新视为过期（通常是 Celery worker 没有在跑），用 stale 标出，不沿用旧状态下结论。

跨模块的数据一律取自对方的服务（函数内延迟导入）：应用列表来自 apps.application.services，
主规则来自 apps.application.services.primary_map 或 apps.proxy.services.primary_rule。
"""
from __future__ import annotations

import json
import logging
import socket
import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urljoin, urlsplit

import httpx
from django.db import DatabaseError, connection, transaction
from django.db.models import F, Q, QuerySet
from django.utils import timezone
from redis.exceptions import RedisError

from apps.system.services import get_config
from common import cache
from common.cache import Keys
from common.exceptions.errors import NOT_FOUND, PARAM_INVALID, BizError
from common.utils.time import format_dt, parse_dt

from ..filters import HealthRecordFilterSet
from ..models import STATUS_HEALTHY, STATUS_UNHEALTHY, HealthCheck

logger = logging.getLogger("uamp.monitor")

STATUS_UNKNOWN = "unknown"
STATUS_CHECKING = "checking"
STATUSES = (STATUS_UNKNOWN, STATUS_CHECKING, STATUS_HEALTHY, STATUS_UNHEALTHY)
# 展示顺序：异常在前，其次未检测 / 检查中，最后正常
_STATUS_RANK = {STATUS_UNHEALTHY: 0, STATUS_UNKNOWN: 1, STATUS_CHECKING: 1, STATUS_HEALTHY: 2}

MAX_REDIRECTS = 3                         # 最多跟随 3 次跳转
REDIRECT_STATUSES = frozenset({301, 302, 303, 307, 308})
USER_AGENT = "UAMP-HealthCheck/1.1"
SUMMARY_TTL = 10                          # 健康汇总缓存 10 秒：健康检查页与工作台共用
RECENT_LIMIT = 12                         # 每个应用展示最近 12 次检查
MIN_INTERVAL = 10                         # health.check_interval_seconds 的下限
ERROR_MAX = 512                           # last_error / app_health_check.error 的列宽

ERROR_TIMEOUT = "超时"
ERROR_REFUSED = "连接被拒绝"
ERROR_DNS = "域名解析失败"
ERROR_CONNECT = "连接失败"
ERROR_RESET = "连接被重置"
ERROR_TLS = "TLS 握手失败"
ERROR_PROTOCOL = "连接中断"
ERROR_UNKNOWN = "探测失败"
_DNS_MARKERS = (
    "name or service not known", "nodename nor servname", "getaddrinfo", "name resolution",
    "temporary failure", "no address associated", "failed to resolve",
)


def _int_config(key: str, default: int, minimum: int = 1) -> int:
    try:
        value = int(get_config(key, default))
    except (TypeError, ValueError):
        return default
    return max(minimum, value)


def _timeout() -> float:
    return float(_int_config("health.timeout_seconds", 5))


def _threshold() -> int:
    return _int_config("health.failure_threshold", 2)


def _interval() -> int:
    return _int_config("health.check_interval_seconds", 60, minimum=MIN_INTERVAL)


def _clip(value: Any, limit: int) -> str | None:
    text = str(value or "").strip()
    return text[:limit] or None


# ------------------------------------------------------------------ 探测地址与判定
def is_healthy(status_code: int) -> bool:
    """2xx / 3xx 为正常；4xx / 5xx 为异常（连接失败、超时由探测函数直接归为异常）。"""
    return 200 <= status_code < 400


def join_health_path(prefix: str, health_path: str | None) -> str:
    """把健康检查路径接在基础路径后面：prefix 形如 "" 或 "/app"，health_path 形如 "/" 或 "/health"。

    健康检查路径只取其中的路径与查询串：无论填成什么样（带协议、带主机名、以 // 开头），拼出来的地址都仍然
    落在目标主机上，探测不会跑到已校验的网段之外。
    """
    suffix = str(health_path or "").strip().strip("/").partition("#")[0]
    if not prefix and not suffix:
        return "/"
    return prefix + "/" + suffix


def build_probe_url(
    *,
    scheme: str,
    host: str,
    port: int,
    path_mode: str,
    access_path: str,
    target_path: str,
    health_path: str | None = "/",
) -> str:
    """探测地址：目标协议 + 目标地址 + 端口，接上基础路径，再拼健康检查路径。

    基础路径取"用户访问应用时，应用实际收到的前缀"：剥离模式取目标路径（/data/x → <目标路径>x），
    保留模式取访问路径（/analysis/x 原样转发），探测的因此是应用对外提供服务的那个位置。
    例：http://10.0.0.11:8081/、http://10.0.0.12:8082/analysis/、http://10.0.0.13:8083/app/health。
    """
    base = target_path if path_mode == "strip" else str(access_path)
    trimmed = str(base).strip("/")
    return f"{scheme}://{host}:{port}{join_health_path('/' + trimmed if trimmed else '', health_path)}"


def probe_target(app: Any, rule: Any) -> str:
    """某个应用的探测地址：主规则的目标 + 应用的健康检查路径。"""
    return probe_url(rule, app.health_path)


_UNSET = object()                          # 区分"没传健康检查路径"与"显式传 None（按根路径处理）"


def probe_url(rule: Any, health_path: Any = _UNSET) -> str:
    """从一条规则（协议、地址、端口、访问路径、目标路径、转发模式）拼出探测地址。

    不显式给健康检查路径时取规则对象上带的 health_path（设计文档：探测地址最后拼健康检查路径，
    路径属于应用/规则配置，不该被默认参数 "/" 悄悄盖掉）；probe_target 传的是应用配置的健康检查路径。
    """
    if health_path is _UNSET:
        health_path = getattr(rule, "health_path", None) or "/"
    return build_probe_url(
        scheme=rule.target_scheme, host=rule.target_host, port=rule.target_port, path_mode=rule.path_mode,
        access_path=rule.access_path, target_path=rule.target_path, health_path=health_path,
    )


# ------------------------------------------------------------------ 探测
@dataclass(frozen=True)
class ProbeResult:
    """一次探测的结果。status 是这一次的判定（healthy / unhealthy）；应用上的状态还要经过防抖。"""

    status: str
    http_status: int | None          # 连接失败或超时为空
    latency_ms: int | None
    error: str | None
    checked_at: datetime


def _elapsed_ms(started: float) -> int:
    return max(0, int((time.perf_counter() - started) * 1000))


def _same_target_redirect(current: str, location: str) -> str | None:
    """跳转目标仍在同一个协议、主机与端口上时返回它，否则返回 None（不跟随）。"""
    try:
        target = urljoin(current, location.strip())
        before, after = urlsplit(current), urlsplit(target)
        same = (before.scheme, before.hostname, before.port) == (after.scheme, after.hostname, after.port)
    except ValueError:                              # 端口或地址不合法
        return None
    return target if same else None


def describe_error(exc: BaseException) -> str:
    """把探测异常翻译成给管理员看的原因，写进 app_health_check.error 与应用摘要。

    沿着异常链（httpx → httpcore → 系统调用）找有明确含义的类型；找不到时按错误文字判断。
    """
    texts: list[str] = []
    current: BaseException | None = exc
    for _ in range(10):
        if current is None:
            break
        texts.append(f"{type(current).__name__} {current}".lower())
        if isinstance(current, httpx.TimeoutException | TimeoutError):
            return ERROR_TIMEOUT
        if isinstance(current, ConnectionRefusedError):
            return ERROR_REFUSED
        if isinstance(current, socket.gaierror):
            return ERROR_DNS
        if isinstance(current, ssl.SSLError):       # 含证书校验失败
            return ERROR_TLS
        if isinstance(current, ConnectionResetError):
            return ERROR_RESET
        context = current.__context__
        current = current.__cause__ or (context if isinstance(context, OSError | httpx.HTTPError) else None)
    joined = " ".join(texts)
    if "refused" in joined:
        return ERROR_REFUSED
    if any(marker in joined for marker in _DNS_MARKERS):
        return ERROR_DNS
    if isinstance(exc, httpx.ConnectError):     # ConnectError 是 NetworkError 的子类，必须先判：
        return ERROR_CONNECT                    # 连接建立失败按"连接失败"报（文档第 25 行），不能落进"连接中断"
    if isinstance(exc, httpx.ReadError | httpx.WriteError | httpx.RemoteProtocolError | httpx.NetworkError):
        return ERROR_PROTOCOL
    return ERROR_UNKNOWN


def probe(url: str, *, timeout: float, transport: httpx.BaseTransport | None = None) -> ProbeResult:
    """对探测地址发一个 HTTP GET：超时 timeout 秒，最多跟随 3 次跳转，不带任何凭据。

    - 只看状态码，不读响应体（健康检查地址可能返回很大的页面）；
    - 不校验上游证书：与 Nginx 代理应用时一致（默认不校验），否则用自签证书的应用永远是异常；
    - 只跟随仍在同一主机与端口上的跳转。跳到别处的 3xx 不跟随，3xx 本身即视为正常：目标的网段是校验过的，
      跟着跳转走会探测到网段之外。
    """
    checked_at = timezone.now()
    started = time.perf_counter()
    status = 0
    try:
        with httpx.Client(
            timeout=httpx.Timeout(timeout, connect=timeout), follow_redirects=False, trust_env=False,
            verify=False, transport=transport, headers={"User-Agent": USER_AGENT},
        ) as client:
            current = url
            for _ in range(MAX_REDIRECTS + 1):
                with client.stream("GET", current) as response:
                    status = response.status_code
                    location = response.headers.get("location")
                if status not in REDIRECT_STATUSES or not location:
                    break
                target = _same_target_redirect(current, location)
                if target is None:
                    break
                current = target
    except Exception as exc:                # 连接失败、超时、协议错误、地址不合法……一律归为异常，原因记在结果里
        return ProbeResult(STATUS_UNHEALTHY, None, _elapsed_ms(started), describe_error(exc), checked_at)
    healthy = is_healthy(status)
    return ProbeResult(
        STATUS_HEALTHY if healthy else STATUS_UNHEALTHY, status, _elapsed_ms(started),
        None if healthy else f"HTTP {status}", checked_at,
    )


# ------------------------------------------------------------------ 数据来源（别组的服务，延迟导入）
def load_active_apps() -> list[Any]:
    """启用中的应用，按 sort、id 升序。"""
    from apps.application.services import apps_by_ids, list_active_app_ids

    apps = apps_by_ids(list_active_app_ids())
    return sorted(apps.values(), key=lambda app: (app.sort, app.pk))


def load_app(app_id: int) -> Any | None:
    """按 id 取应用；不存在或已删除时返回 None。"""
    from apps.application.services import apps_by_ids

    return apps_by_ids({app_id}).get(app_id)


def primary_rules(apps: list[Any]) -> dict[int, Any]:
    """一批应用各自的主规则 {application_id: ProxyRule}，没有主规则的应用不在其中。

    应用模块提供了 primary_map（一次查询）就用它；没有就经代理模块的 primary_rule 逐个取。
    """
    from apps.application import services as application_services

    primary_map = getattr(application_services, "primary_map", None)
    if callable(primary_map):
        return primary_map(apps)
    from apps.proxy.services import primary_rule

    result: dict[int, Any] = {}
    for app in apps:
        rule = primary_rule(app.pk)
        if rule is not None:
            result[app.pk] = rule
    return result


# ------------------------------------------------------------------ 执行一次检查
def _apply_summary(app: Any, result: ProbeResult) -> bool:
    """把一次结果写到应用表的摘要上。返回 False 表示这次的结果比已有的旧（并发检查），不采用。

    只用 QuerySet.update() 改摘要字段：不走 save()，免得每次检查都改动应用的更新人与更新时间。
    """
    rows = type(app).objects.filter(pk=app.pk)
    # 并发时只接受不早于已有结果的那一次，旧结果不会覆盖新结果
    newer = Q(last_check_at__isnull=True) | Q(last_check_at__lte=result.checked_at)
    summary = {
        "last_check_at": result.checked_at,
        "last_http_status": result.http_status,
        "last_latency_ms": result.latency_ms,
    }
    if result.status == STATUS_HEALTHY:
        applied = rows.filter(newer).update(health_status=STATUS_HEALTHY, failed_count=0, last_error=None, **summary)
    else:
        error = _clip(result.error, ERROR_MAX)
        applied = rows.filter(newer).update(failed_count=F("failed_count") + 1, last_error=error, **summary)
        if applied:
            # 防抖：连续失败达到阈值才标为异常；没达到时状态保持不变（未检测仍是未检测，正常仍是正常）
            rows.filter(failed_count__gte=_threshold()).update(health_status=STATUS_UNHEALTHY)
    return bool(applied)


def run_check(
    app: Any, rule: Any, *, http_get: Callable[..., ProbeResult] | None = None, timeout: float | None = None
) -> ProbeResult:
    """检查一个应用：探测一次，写一条 app_health_check，并更新应用上的摘要（防抖）。"""
    result = (http_get or probe)(probe_target(app, rule), timeout=_timeout() if timeout is None else timeout)
    try:
        with transaction.atomic():
            if _apply_summary(app, result):
                HealthCheck.objects.create(
                    application_id=app.pk, status=result.status, http_status=result.http_status,
                    latency_ms=result.latency_ms, error=_clip(result.error, ERROR_MAX), checked_at=result.checked_at,
                )
    finally:
        # 结果已经落库，"检查中"标记可以撤了；汇总缓存作废，页面下一次取到的是新结果
        cache.delete(Keys.HEALTH_CHECKING.format(app_id=app.pk), Keys.HEALTH_SUMMARY)
    return result


def check_app_now(app_id: int) -> dict[str, Any]:
    """"立即检查"：跳过调度，同步探测一次并返回结果（通常 1 秒内），不经过 Celery。

    返回 {status, http_status, latency_ms, error, checked_at}。status 是应用当前的健康状态（已防抖），
    与列表里显示的一致：连续失败没达到阈值时它不会变成异常。
    """
    app = load_app(app_id)
    if app is None:
        raise BizError(NOT_FOUND) from None
    rule = primary_rules([app]).get(app_id)
    if rule is None:
        raise BizError(PARAM_INVALID, detail="应用没有主规则，无法确定健康检查地址") from None
    result = run_check(app, rule)
    status = type(app).objects.filter(pk=app_id).values_list("health_status", flat=True).first() or STATUS_UNKNOWN
    return {
        "status": status, "http_status": result.http_status, "latency_ms": result.latency_ms,
        "error": result.error, "checked_at": format_dt(result.checked_at),
    }


# ------------------------------------------------------------------ 调度
def dispatch_targets() -> list[Any]:
    """这一轮需要检查的应用：启用且参与健康检查。"""
    return [app for app in load_active_apps() if app.health_enabled]


def mark_dispatching(app_ids: list[int], *, timeout: float | None = None) -> None:
    """派发时写"检查中"标记，任务返回结果后清除。标记带过期时间：任务丢失时界面会自动回到上一次的结果。"""
    seconds = timeout if timeout is not None else _timeout()
    ttl = max(30, int(seconds * 5) + 10)          # 一次探测最坏情况：连接 + 最多 4 次请求
    for app_id in app_ids:
        cache.set(Keys.HEALTH_CHECKING.format(app_id=app_id), time.time(), ttl)


def due_for_dispatch(*, now: datetime | None = None) -> bool:
    """到了下一次派发的时刻吗：距上一次派发已满 health.check_interval_seconds。没有记录时立即派发。"""
    now = now or timezone.now()
    last = cache.get(Keys.HEALTH_LAST_DISPATCH)
    if not last:
        return True                              # 键被淘汰或第一次运行：宁可多检查一次
    try:
        previous = parse_dt(last)
    except BizError:
        return True
    elapsed = (now - previous).total_seconds()
    return elapsed >= _interval() or elapsed < -60      # 时钟被往回拨过：不等待


def mark_dispatched(*, now: datetime | None = None) -> None:
    now = now or timezone.now()
    cache.set(Keys.HEALTH_LAST_DISPATCH, format_dt(now), max(600, _interval() * 20))


# ------------------------------------------------------------------ 汇总
def _checking_ids(app_ids: list[int]) -> set[int]:
    """哪些应用还带着"检查中"标记（一次 MGET）。Redis 故障时按没有标记处理：界面回到上一次的结果。"""
    if not app_ids:
        return set()
    keys = [Keys.HEALTH_CHECKING.format(app_id=app_id) for app_id in app_ids]
    try:
        values = cache.get_client().mget(keys)
    except (OSError, RedisError, ValueError):
        return set()
    return {app_id for app_id, value in zip(app_ids, values, strict=True) if value is not None}


# 每个应用最近 12 次检查：一次查询。LATERAL 让每个应用只沿索引 (application_id, checked_at) 倒着读 12 条，
# 不必把保留期内的全部记录都算一遍窗口函数
_RECENT_SQL = f"""
SELECT a.id, h.id, h.status, h.http_status, h.latency_ms, h.checked_at
FROM JSON_TABLE(%s, '$[*]' COLUMNS (id BIGINT PATH '$')) AS a
JOIN LATERAL (
    SELECT id, status, http_status, latency_ms, checked_at
    FROM {HealthCheck._meta.db_table}
    WHERE application_id = a.id AND is_deleted = 0
    ORDER BY checked_at DESC, id DESC
    LIMIT {RECENT_LIMIT}
) h ON TRUE
ORDER BY a.id, h.checked_at DESC, h.id DESC
"""


def _recent_checks(app_ids: list[int]) -> dict[int, list[dict[str, Any]]]:
    """{application_id: [最近 12 次检查，新的在前]}，没有记录时为空列表。"""
    if not app_ids:
        return {}
    rows: list[tuple] = []
    try:
        with connection.cursor() as cur:
            cur.execute(_RECENT_SQL, (json.dumps(list(app_ids)),))
            rows = cur.fetchall()
    except DatabaseError:
        logger.warning("读取最近检查记录失败，改为逐个应用查询", exc_info=True)
        rows = _recent_checks_fallback(app_ids)
    result: dict[int, list[dict[str, Any]]] = {app_id: [] for app_id in app_ids}
    for app_id, _row_id, status, http_status, latency_ms, checked_at in rows:
        result.setdefault(app_id, []).append({
            "status": status, "http_status": http_status, "latency_ms": latency_ms, "checked_at": format_dt(checked_at),
        })
    return result


def _recent_checks_fallback(app_ids: list[int]) -> list[tuple]:
    rows: list[tuple] = []
    for app_id in app_ids:
        latest = (
            HealthCheck.objects.filter(application_id=app_id).order_by("-checked_at", "-id").values_list(
                "application_id", "id", "status", "http_status", "latency_ms", "checked_at",
            )[:RECENT_LIMIT]
        )
        rows.extend(latest)
    return rows


def build_apps_health(*, now: datetime | None = None) -> dict[str, Any]:
    """实时汇总（不经缓存）：启用中的应用的健康状态，异常在前。"""
    now = now or timezone.now()
    apps = load_active_apps()
    rules = primary_rules(apps)
    checking = _checking_ids([app.pk for app in apps])
    recent = _recent_checks([app.pk for app in apps])
    stale_after = timedelta(seconds=_interval() * 3)      # 超过"检查间隔 × 3"没有新结果：数据已过期
    items: list[dict[str, Any]] = []
    probeable = fresh = 0
    for app in apps:
        rule = rules.get(app.pk)
        status = app.health_status if app.health_status in (STATUS_HEALTHY, STATUS_UNHEALTHY) else STATUS_UNKNOWN
        if app.pk in checking or app.health_status == STATUS_CHECKING:
            status = STATUS_CHECKING
        stale = False
        if app.health_enabled and rule is not None:
            # 参与检查的应用：结果过期通常是 Celery worker 没有在跑；从不检查的应用谈不上过期
            probeable += 1
            stale = now - (app.last_check_at or app.created_at) > stale_after
            fresh += 0 if stale else 1
        items.append({
            "application_id": app.pk,
            "app_code": app.code,
            "name": app.name,
            "icon": app.icon or "",                        # 空 = 前端显示首字母
            "status": status,
            "last_check_at": format_dt(app.last_check_at),
            "last_http_status": app.last_http_status,
            "last_latency_ms": app.last_latency_ms,
            "last_error": app.last_error,
            "failed_count": app.failed_count or 0,
            "url": f"{rule.access_path}/" if rule is not None else None,      # 门户访问地址：主规则路径加末尾斜杠
            "stale": stale,
            "recent": recent.get(app.pk, []),
        })
    # 稳定排序：异常 → 未检测 / 检查中 → 正常；同一种状态内保持 sort、id 的顺序
    items.sort(key=lambda item: _STATUS_RANK.get(item["status"], 1))
    summary: dict[str, int] = {"total": len(items)}
    for name in (STATUS_HEALTHY, STATUS_UNHEALTHY, STATUS_UNKNOWN, STATUS_CHECKING):
        summary[name] = sum(1 for item in items if item["status"] == name)
    return {
        "generated_at": format_dt(now),
        "stale": probeable > 0 and fresh == 0,            # 参与检查的应用全部过期：worker 多半没有在跑
        "summary": summary,
        "apps": items,
    }


def apps_health(force_refresh: bool = False) -> dict[str, Any]:
    """全部启用应用的健康汇总 {generated_at, stale, summary, apps: AppHealth[]}。

    结果缓存 10 秒（健康检查页与工作台共用），force_refresh 时跳过缓存。
    """
    if not force_refresh:
        cached = cache.get(Keys.HEALTH_SUMMARY)
        if isinstance(cached, dict) and isinstance(cached.get("apps"), list):
            return cached
    data = build_apps_health()
    cache.set(Keys.HEALTH_SUMMARY, data, SUMMARY_TTL)
    return data


def collect_alerts() -> list[dict[str, Any]]:
    """健康检查相关的告警 [{level, code, message, app_code}]。

    异常应用（error）、数据过期（warning）、没有主规则（warning）。读的是汇总缓存，工作台刷新再频繁
    也不会多查库。Nginx 相关的告警由工作台从 nginx_status() 另行合并。
    """
    data = apps_health()
    alerts: list[dict[str, Any]] = []
    for item in data.get("apps", []):
        title = f"应用「{item['name']}」（{item['app_code']}）"
        if item["status"] == STATUS_UNHEALTHY:
            alerts.append({
                "level": "error", "code": "app.unhealthy", "app_code": item["app_code"],
                "message": f"{title}健康检查异常：{item['last_error'] or '连续探测失败'}",
            })
        if item["stale"] and not data["stale"]:
            alerts.append({
                "level": "warning", "code": "health.stale", "app_code": item["app_code"],
                "message": f"{title}的健康检查数据已过期，通常是 Celery worker 未运行",
            })
        if item["url"] is None:
            alerts.append({
                "level": "warning", "code": "app.no_rule", "app_code": item["app_code"],
                "message": f"{title}没有主规则：无法通过平台访问，也不进行健康检查",
            })
    if data["stale"]:
        alerts.append({
            "level": "warning", "code": "health.stale", "app_code": None,
            "message": "健康检查数据已过期：超过三个检查间隔没有新的结果，通常是 Celery worker 未运行",
        })
    return alerts


def filter_health_records(app_id: int, query: dict[str, Any]) -> QuerySet[HealthCheck]:
    """单个应用的检查记录（趋势）：status、时间范围筛选，新的在前。走索引 (application_id, checked_at)。"""
    queryset = HealthCheck.objects.filter(application_id=app_id)
    start, end = query.get("start_time"), query.get("end_time")
    if start is not None:
        queryset = queryset.filter(checked_at__gte=start)
    if end is not None:
        queryset = queryset.filter(checked_at__lte=end)
    return HealthRecordFilterSet(data=query, queryset=queryset).qs.order_by("-checked_at", "-id")


__all__ = [
    "STATUSES",
    "STATUS_CHECKING",
    "STATUS_UNKNOWN",
    "ProbeResult",
    "apps_health",
    "build_apps_health",
    "build_probe_url",
    "check_app_now",
    "collect_alerts",
    "describe_error",
    "dispatch_targets",
    "due_for_dispatch",
    "filter_health_records",
    "is_healthy",
    "join_health_path",
    "mark_dispatched",
    "mark_dispatching",
    "probe",
    "probe_url",
    "run_check",
]
