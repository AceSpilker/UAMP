"""门户菜单：以"当前会话已授权的应用"为数据源，叠加启用状态、显示开关与排序，再按分组组织。前端只负责渲染。"""
from __future__ import annotations

from apps.app_group.models import AppGroup
from apps.proxy.models import ProxyRule

from ..models import Application

OTHER_CODE = "OTHER"
OTHER_NAME = "其他应用"


def portal_apps(app_ids) -> dict[int, str]:
    """可以出现在门户菜单里的应用及其访问路径前缀 {application_id: access_path}。

    条件：在授权范围内、启用、显示在门户、并且主规则（未删除）是启用的——没有任何启用主规则的应用不出现在菜单中。
    """
    wanted = {int(item) for item in (app_ids or ()) if item}
    if not wanted:
        return {}
    app_ids_in = list(Application.objects.filter(id__in=wanted, is_active=True, show_in_portal=True)
                      .values_list("id", flat=True))
    if not app_ids_in:
        return {}
    primaries: dict[int, ProxyRule] = {}
    for rule in ProxyRule.objects.filter(is_primary=True, application_id__in=app_ids_in):
        primaries[rule.application_id] = rule
    # 没有标记主规则的应用：id 最小的那条就是主规则（与代理规则服务里的口径一致）
    missing = set(app_ids_in) - primaries.keys()
    if missing:
        for rule in ProxyRule.objects.filter(application_id__in=missing).order_by("id"):
            primaries.setdefault(rule.application_id, rule)
    return {app_id: rule.access_path for app_id, rule in primaries.items() if rule.is_active}


def build_portal_menu(app_ids) -> list[dict]:
    """门户菜单 PortalMenuGroup[]：[{code, name, icon, apps: [{code, name, icon, description, url}]}]。

    - 分组按 sort、id 升序，组内应用按 sort、id 升序；
    - 没有分组、或所在分组已停用的应用归入内置分组"其他应用"；
    - 没有应用的分组不返回。每次直接读库，不走缓存：菜单管理保存后立即生效。
    """
    paths = portal_apps(app_ids)
    if not paths:
        return []
    apps = list(Application.objects.filter(id__in=paths.keys()))
    groups = {group.pk: group for group in AppGroup.objects.order_by("sort", "id")}

    def sort_key(app: Application) -> tuple:
        return (app.sort, app.pk)

    buckets: dict[int, list[Application]] = {group_id: [] for group_id in groups}
    orphans: list[Application] = []
    for app in sorted(apps, key=sort_key):
        group = groups.get(app.group_id)
        if group is None or not group.is_active:
            orphans.append(app)
        else:
            buckets[group.pk].append(app)

    def item(app: Application) -> dict:
        return {
            "code": app.code,
            "name": app.name,
            "icon": app.icon or "",
            "description": app.description or "",
            "url": paths[app.pk] + "/",
        }

    def group_item(code: str, name: str, icon: str, members: list[Application]) -> dict:
        apps = [item(app) for app in sorted(members, key=sort_key)]
        return {"code": code, "name": name, "icon": icon or "", "apps": apps}

    menu = []
    other = next((group for group in groups.values() if group.code == OTHER_CODE), None)
    for group in sorted(groups.values(), key=lambda g: (g.sort, g.pk)):
        members = list(buckets[group.pk])
        if group is other:
            members += orphans
        if members:
            menu.append(group_item(group.code, group.name, group.icon or "", members))
    if orphans and other is None:
        # 预置分组还没有初始化：仍然给这些应用一个去处
        menu.append(group_item(OTHER_CODE, OTHER_NAME, "", orphans))
    return menu


__all__ = ["OTHER_CODE", "build_portal_menu", "portal_apps"]
