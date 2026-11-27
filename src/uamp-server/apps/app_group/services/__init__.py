"""应用分组服务。其他组只依赖这里导出的 list_groups() 与 init_data()（初始化命令写入预置分组）。"""
from __future__ import annotations

from django.db import IntegrityError, transaction
from django.db.models import Count, Q
from django.utils import timezone

from apps.application.models import Application
from common.context import get_admin_id
from common.exceptions.errors import DATA_CONFLICT, NOT_FOUND, BizError, param_error

from ..models import AppGroup

# 预置分组：编码、名称、说明、排序（"其他应用"排在最后）。初始化命令 init_data 幂等写入。
PRESET_GROUPS = (
    ("DATA_MGMT", "数据管理", "数据类系统", 10),
    ("BIZ_MGMT", "业务管理", "业务类系统", 20),
    ("OPS_TOOL", "运维工具", "运维类工具", 30),
    ("DEV_TOOL", "开发工具", "开发类工具", 40),
    ("OTHER", "其他应用", "内置分组：未指定分组的应用归入此处", 999),
)


def init_data() -> list[str]:
    """幂等写入预置分组，返回本次新建或恢复的分组编码（都不缺时为空列表）。

    - 已存在的分组原样保留（预置分组可以改名、换图标、排序）。
    - 某个预置编码只剩一条已删除的行（初始化之前有人用这个编码建过自定义分组又删了）：恢复这一行而不是跳过，
      否则这个编码被永久占着，预置分组永远建不出来。恢复时清掉删除标记、置为内置并启用、排序取预置值
      （保证"其他应用"排在最后）；名称与说明有内容就保留，为空才填预置值。
    """
    preset_codes = {code for code, _name, _description, _sort in PRESET_GROUPS}
    existing = set(AppGroup.objects.filter(code__in=preset_codes).values_list("code", flat=True))
    created = []
    for code, name, description, sort in PRESET_GROUPS:
        if code in existing:
            continue
        try:
            with transaction.atomic():
                deleted = AppGroup.all_objects.filter(code=code, is_deleted=True).order_by("id").first()
                if deleted is not None:
                    deleted.is_deleted, deleted.is_builtin, deleted.is_active = False, True, True
                    deleted.sort = sort
                    if not (deleted.name or "").strip():
                        deleted.name = name
                    if not (deleted.description or "").strip():
                        deleted.description = description
                    deleted.save(update_fields=["is_deleted", "is_builtin", "is_active", "sort", "name", "description"])
                else:
                    AppGroup(code=code, name=name, description=description, sort=sort, is_active=True,
                             is_builtin=True).save()
        except IntegrityError:                     # 并发执行时已被写入
            continue
        created.append(code)
    return created


def _stamp() -> dict:
    return {"updated_by": get_admin_id(), "updated_at": timezone.now()}


def list_groups() -> list[AppGroup]:
    """全部分组（含组内应用数），按 sort、id 升序。"""
    return list(
        AppGroup.objects.annotate(app_count=Count("applications", filter=Q(applications__is_deleted=False)))
        .order_by("sort", "id")
    )


def get_group(group_id: int) -> AppGroup:
    group = AppGroup.objects.filter(pk=group_id).first()
    if group is None:
        raise BizError(NOT_FOUND, detail="分组不存在") from None
    return group


def app_count(group_id: int) -> int:
    return Application.objects.filter(group_id=group_id).count()


def create_group(data: dict) -> AppGroup:
    # 编码删除后仍然占用（会出现在日志里，不允许被新分组复用），所以连同已删除的一起查
    if AppGroup.all_objects.filter(code=data["code"]).exists():
        raise BizError(DATA_CONFLICT, detail=f"分组编码 {data['code']} 已存在") from None
    # 名称唯一：设计文档（app-authz-design.md 字段表）写的是"同一父级下唯一"，但分组实际没有层级，按全局唯一实现；
    # 已删除的分组不再占用名称（门户与后台都不再显示），可以复用
    if AppGroup.objects.filter(name=data["name"]).exists():
        raise BizError(DATA_CONFLICT, detail=f"分组名称 {data['name']} 已存在") from None
    group = AppGroup(**data)
    try:
        with transaction.atomic():
            group.save()
    except IntegrityError:
        raise BizError(DATA_CONFLICT, detail=f"分组编码 {data['code']} 已存在") from None
    return group


def update_group(group: AppGroup, data: dict) -> AppGroup:
    """更新名称、图标、说明、排序、状态。编码不可修改；名称在未删除分组内全局唯一（文档写"同一父级下唯一"，
    分组实际没有层级，按全局唯一实现），沿用与编码重复一致的 DATA_CONFLICT 错误形态。"""
    new_name = data.get("name")
    if (new_name is not None and new_name != group.name
            and AppGroup.objects.exclude(pk=group.pk).filter(name=new_name).exists()):
        raise BizError(DATA_CONFLICT, detail=f"分组名称 {new_name} 已存在") from None
    for name in ("name", "icon", "description", "sort", "is_active"):
        if name in data:
            setattr(group, name, data[name])
    group.save()
    return group


def delete_group(group: AppGroup) -> None:
    """逻辑删除。内置分组不可删除；自定义分组删除时组内应用必须为 0。"""
    if group.is_builtin:
        raise BizError(DATA_CONFLICT, detail="内置分组不可删除")
    count = app_count(group.pk)
    if count:
        raise BizError(DATA_CONFLICT, detail=f"分组下还有 {count} 个应用，请先迁移到其他分组")
    group.delete()


def sort_groups(orders: list[dict]) -> None:
    """批量排序 {orders: [{id, sort}]}。"""
    values = {item["id"]: item["sort"] for item in orders}
    if not values:
        return
    found = set(AppGroup.objects.filter(id__in=values).values_list("id", flat=True))
    missing = sorted(set(values) - found)
    if missing:
        raise BizError(NOT_FOUND, detail="分组不存在：" + "、".join(f"#{item}" for item in missing)) from None
    with transaction.atomic():
        for group_id, sort in values.items():
            AppGroup.objects.filter(id=group_id).update(sort=sort, **_stamp())


# ------------------------------------------------------------------ 应用菜单管理（分组 → 应用的树）
def portal_menu_data() -> dict:
    """{groups: MenuGroup[], ungrouped: MenuApp[]}：全部分组连同组内应用（不看启用状态），加上没有分组的应用。"""
    groups = list(AppGroup.objects.order_by("sort", "id"))
    apps = list(Application.objects.order_by("sort", "id"))
    tree: dict[int, list] = {group.pk: [] for group in groups}
    ungrouped: list[Application] = []
    for app in apps:
        if app.group_id in tree:
            tree[app.group_id].append(app)
        else:
            ungrouped.append(app)                 # 没有分组，或分组已被删除
    return {
        "groups": [{"group": group, "apps": tree[group.pk]} for group in groups],
        "ungrouped": ungrouped,
    }


def save_portal_menu(data: dict) -> None:
    """整体保存：分组的排序，应用的排序、显示开关、所属分组。一个事务；分组必须存在。"""
    group_orders = {item["id"]: item["sort"] for item in data.get("groups") or []}
    app_items = data.get("apps") or []
    with transaction.atomic():
        if group_orders:
            found = set(AppGroup.objects.filter(id__in=group_orders).values_list("id", flat=True))
            missing = sorted(set(group_orders) - found)
            if missing:
                raise BizError(NOT_FOUND, detail="分组不存在：" + "、".join(f"#{item}" for item in missing)) from None
            for group_id, sort in group_orders.items():
                AppGroup.objects.filter(id=group_id).update(sort=sort, **_stamp())
        group_ids = {item["group_id"] for item in app_items if item.get("group_id") is not None}
        found = set(AppGroup.objects.filter(id__in=group_ids).values_list("id", flat=True)) if group_ids else set()
        for item in app_items:
            group_id = item.get("group_id")
            if group_id is not None and group_id not in found:
                raise param_error(f"apps[{item['id']}].group_id", f"分组 #{group_id} 不存在") from None
            fields = _stamp()
            if "sort" in item:
                fields["sort"] = int(item["sort"])
            if "show_in_portal" in item:
                fields["show_in_portal"] = bool(item["show_in_portal"])
            if "group_id" in item:
                fields["group_id"] = group_id
            Application.objects.filter(pk=item["id"]).update(**fields)


__all__ = [
    "PRESET_GROUPS",
    "app_count",
    "create_group",
    "delete_group",
    "get_group",
    "init_data",
    "list_groups",
    "portal_menu_data",
    "save_portal_menu",
    "sort_groups",
    "update_group",
]
