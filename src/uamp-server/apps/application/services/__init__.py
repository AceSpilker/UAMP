"""应用服务。其他组只依赖这里导出的名字（第 3 节的模块间接口）：
    list_active_app_ids() -> set[int]                 # uamp:apps:active 缓存
    invalidate_app_cache() -> None
    apps_by_ids(ids) -> dict[int, Application]
    build_portal_menu(app_ids) -> list[dict]          # 门户菜单 PortalMenuGroup[]
    dashboard_stats() -> dict                         # {total, active, unhealthy, unknown}
"""

from .apps import (  # noqa: F401
    app_code_stats,
    check_health,
    create_app,
    delete_app,
    disable_app,
    enable_app,
    primary_map,
    update_app,
)
from .cache import apps_by_ids, dashboard_stats, invalidate_app_cache, list_active_app_ids  # noqa: F401
from .icon_probe import icon_state, probe_app_icon  # noqa: F401
from .icon_store import build_upload  # noqa: F401
from .menu import build_portal_menu  # noqa: F401
