"""监控服务。其他组只依赖这里导出的名字（共享说明第 3 节的模块间接口）：

    check_app_now(app_id) -> dict                 # 同步执行一次健康检查：
                                                  #   {status, http_status, latency_ms, error, checked_at}
    apps_health(force_refresh=False) -> dict      # {generated_at, stale, summary, apps: AppHealth[]}，异常在前
    collect_alerts() -> list[dict]                # [{level, code, message, app_code}]
"""

from .access_log_query import export_access_logs_xlsx  # noqa: F401
from .health import apps_health, check_app_now, collect_alerts  # noqa: F401
from .nginx_status import nginx_status  # noqa: F401
