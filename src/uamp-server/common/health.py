"""探针：GET /healthz 进程存活；GET /readyz 平台就绪（数据库与 Redis 连通、迁移已执行）。

两个探针含义不同，不能合并：/healthz 由 Nginx 直接应答（入口存活），后端这里的同名接口留给
容器健康检查与直连调试；/readyz 供发布前检查与负载均衡探活。导入阶段不连接任何外部实例。
"""
import logging

from django.db import connection
from django.http import HttpResponse

from . import cache

logger = logging.getLogger("uamp.request")


def healthz(request):
    return HttpResponse("ok", content_type="text/plain; charset=utf-8")


def readyz(request):
    """数据库与 Redis 连通、迁移已全部执行才返回 200，否则 503。"""
    reasons = []
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
    except Exception as exc:
        # 不用 django.utils.log.log_response：它无条件读 response.status_code，
        # 而这里 response 尚不存在（None），数据库不可达时会直接 AttributeError 变 500
        logger.warning("就绪检查：数据库不可用 (%s)", exc, extra={"request": request})
        reasons.append("database")
    if not cache.ping():
        reasons.append("redis")
    if "database" not in reasons and not migrations_applied():
        reasons.append("migrations")
    if reasons:
        return HttpResponse("unavailable: " + ", ".join(reasons), status=503, content_type="text/plain; charset=utf-8")
    return HttpResponse("ok", content_type="text/plain; charset=utf-8")


def migrations_applied() -> bool:
    """平台的迁移是否全部执行（忽略 Django 自带的、被排除的 app）。"""
    from django.db.migrations.executor import MigrationExecutor

    executor = MigrationExecutor(connection)
    plan = executor.migration_plan(executor.loader.graph.leaf_nodes())
    return not [m for m in plan if m[0].app_label not in ("auth", "contenttypes", "sessions")]
