"""启用应用缓存与几个给其他组用的小查询。

uamp:apps:active 存"启用中的应用 id"，鉴权接口每个请求都要读它（应用停用或删除后，在线会话的下一次请求即 403）。
Redis 里的数据随时可能被淘汰：读缓存一律容错，读不到就回查数据库；谁改数据谁删键，过期时间只是兜底。
"""
from __future__ import annotations

from django.db.models import Count, Q

from ..models import Application

ACTIVE_TTL = 300                                  # 5 分钟


def list_active_app_ids() -> set[int]:
    """启用中的应用 id 集合。缓存未命中或 Redis 故障时回查数据库（Redis 故障不能影响鉴权）。"""
    from common import cache
    from common.cache import Keys

    cached = cache.get(Keys.APPS_ACTIVE)
    if isinstance(cached, list):
        return {int(item) for item in cached}
    ids = list(Application.objects.filter(is_active=True).values_list("id", flat=True))
    cache.set(Keys.APPS_ACTIVE, ids, ACTIVE_TTL)  # 写失败只是下次再查一遍库
    return set(ids)


def invalidate_app_cache() -> None:
    """应用启停、删除之后调用（必须在事务提交之后：提交前删键，别的请求会用旧数据把缓存重新填上）。"""
    from common import cache
    from common.cache import Keys

    cache.delete(Keys.APPS_ACTIVE)


def apps_by_ids(ids) -> dict[int, Application]:
    """按 id 取应用 {id: Application}，一次查询；已删除的应用不在其中。"""
    wanted = {int(item) for item in (ids or ()) if item}
    if not wanted:
        return {}
    return {app.pk: app for app in Application.objects.filter(id__in=wanted)}


def dashboard_stats() -> dict:
    """工作台的应用统计：{total, active, unhealthy, unknown}。异常与未检测只统计启用中的应用（停用的应用不做检查）。"""
    row = Application.objects.aggregate(
        total=Count("id"),
        active=Count("id", filter=Q(is_active=True)),
        unhealthy=Count("id", filter=Q(is_active=True, health_status="unhealthy")),
        unknown=Count("id", filter=Q(is_active=True, health_status="unknown")),
    )
    return {name: int(row.get(name) or 0) for name in ("total", "active", "unhealthy", "unknown")}


__all__ = ["ACTIVE_TTL", "apps_by_ids", "dashboard_stats", "invalidate_app_cache", "list_active_app_ids"]
