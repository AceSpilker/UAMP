"""冲突检测：保存规则、预览配置、发布配置三个时机各执行一次，用的是同一个函数，比较对象都是全部未删除的规则。

冲突类型：invalid 格式非法、reserved 保留路径、duplicate 完全重复、prefix 前缀包含。
- 冲突检测覆盖全部未删除的规则，不看启用状态：停用的规则同样占住访问路径（唯一索引 uk_proxy_rule_path
  决定同一路径只能有一条未删除行），因此重新启用永远不会撞上别的规则。
- "与已有规则指向同一目标"不是冲突，只是提示，见 same_target_hint。

访问路径的格式与保留路径规则也在这里：/xxx 单段小写，不在平台保留路径内（不区分大小写）。
"""
from __future__ import annotations

from bisect import bisect_left

from django.db import transaction
from django.utils import timezone

from common.context import get_admin_id
from common.exceptions.errors import PATH_CONFLICT, PATH_INVALID, PATH_RESERVED, BizError
from common.validators import ACCESS_PATH_RE, DEFAULT_RESERVED_PATHS

from ..models import ProxyRule

PATH_HINT = "访问路径须以 / 开头，只含小写字母、数字与连字符，以字母或数字开头和结尾，长度不超过 63"


def reserved_paths() -> tuple[str, ...]:
    """平台保留路径（系统参数 nginx.reserved_paths，可在默认基础上增加），统一成小写。"""
    from apps.system.services import get_config

    values = get_config("nginx.reserved_paths", list(DEFAULT_RESERVED_PATHS)) or []
    return tuple(str(item).strip().lower() for item in values if str(item).strip())


def validate_path(value, reserved=None) -> str:
    """访问路径：/xxx 单段小写，字母或数字开头和结尾，最长 63；不在保留路径内。

    保留路径不区分大小写（/Admin、/API 都按保留路径拒绝）；格式则严格区分大小写（/Data 不接受，
    common.validators.validate_access_path 会先转小写再判断，这里不借用它）。
    """
    text = str(value or "").strip()
    reserved = tuple(item.lower() for item in reserved) if reserved is not None else reserved_paths()
    if text.lower() in reserved:
        raise BizError(PATH_RESERVED, detail=f"访问路径 {text.lower()} 为平台保留路径") from None
    if not ACCESS_PATH_RE.fullmatch(text) or text.endswith("-"):
        raise BizError(PATH_INVALID, detail=PATH_HINT) from None
    return text


def _conflict(kind: str, access_path, rule_id, message: str) -> dict:
    return {"type": kind, "access_path": access_path, "rule_id": rule_id, "message": message}


def check_conflicts(access_path: str, target_host: str | None = None, exclude_id: int | None = None,
                    active_only: bool = False) -> list[dict]:
    """一条访问路径与已有规则的冲突，返回 [{type, access_path, rule_id, message}]，空列表表示没有冲突。

    exclude_id：排除的规则 id（编辑、启用时传规则自己）。
    默认与全部未删除的规则比较，停用的规则同样占住路径；active_only=True 只与启用的规则比前缀，
    供"历史上需要只看启用规则"的调用方使用（当前没有这样的调用方）。
    target_host 只为调用方保持签名一致而保留：同目标只是提示，不属于冲突，见 same_target_hint。
    """
    value = str(access_path or "").strip()
    try:
        validate_path(value)
    except BizError as exc:
        kind = "reserved" if exc.code == PATH_RESERVED else "invalid"
        return [_conflict(kind, value, None, str((exc.data or {}).get("detail") or exc.message))]

    rows = ProxyRule.objects.all()
    if exclude_id:
        rows = rows.exclude(pk=exclude_id)
    rows = list(rows.values("id", "name", "access_path", "is_active"))

    conflicts = []
    exact = next((row for row in rows if row["access_path"] == value), None)
    if exact is not None:
        conflicts.append(_conflict("duplicate", value, exact["id"], f"访问路径 {value} 与规则「{exact['name']}」重复"))
    boundary = value + "/"
    for row in rows:
        if active_only and not row["is_active"]:
            continue
        other = row["access_path"]
        if other.startswith(boundary) or value.startswith(other + "/"):
            conflicts.append(
                _conflict("prefix", other, row["id"], f"访问路径 {value} 与规则「{row['name']}」（{other}）互为前缀"),
            )
    return conflicts


def conflict_error(conflicts: list[dict]) -> BizError:
    """冲突不为空时抛的 30003：data 给出冲突的规则与一句可读的说明。"""
    messages = list(dict.fromkeys(item["message"] for item in conflicts))
    return BizError(PATH_CONFLICT, data={"conflicts": conflicts, "detail": "；".join(messages)})


def all_conflicts() -> list[dict]:
    """全部未删除规则之间的冲突（预览、发布用）：保留路径、格式、互为前缀，不看启用状态。一次查询，不在循环里访问数据库。"""
    reserved = reserved_paths()
    rows = list(ProxyRule.objects.values("id", "name", "access_path", "is_active"))
    by_path = {row["access_path"]: row for row in rows}
    paths = sorted(by_path)

    conflicts = []
    for row in rows:
        path = row["access_path"]
        try:
            validate_path(path, reserved)
        except BizError as exc:
            kind = "reserved" if exc.code == PATH_RESERVED else "invalid"
            conflicts.append(_conflict(kind, path, row["id"], str((exc.data or {}).get("detail") or exc.message)))
            continue
        # 互为前缀以 / 为边界。合法路径都是单段，正常数据不会命中；这里兜住历史数据与被放宽过的格式
        rivals = [
            by_path[path[:index]] for index in range(1, len(path))
            if path[index] == "/" and path[:index] in by_path
        ]
        cursor = bisect_left(paths, path + "/")
        while cursor < len(paths) and paths[cursor].startswith(path + "/"):
            rivals.append(by_path[paths[cursor]])
            cursor += 1
        for other in rivals:
            conflicts.append(
                _conflict("prefix", other["access_path"], other["id"],
                          f"访问路径 {path} 与规则「{other['name']}」（{other['access_path']}）互为前缀"),
            )
            # 两侧都是冲突方：同步状态时两边都应排除出参与生成的范围
            conflicts.append(
                _conflict("prefix", path, row["id"],
                          f"访问路径 {other['access_path']} 与规则「{row['name']}」（{path}）互为前缀"),
            )
    return conflicts


def sync_conflict_status() -> list[dict]:
    """把全量冲突检测结果写回规则的 config_status，返回冲突清单。

    三个时机（保存、预览、发布）用的同一套比较：全部未删除的规则，不看启用状态。
    只有启用中的规则参与生成，所以只有它们会被标记为 conflict（不参与生成）；
    冲突的停用规则保持 disabled（本来就不生成），不再冲突的启用规则回到 pending。
    预览与发布前各调用一次。
    """
    conflicts = all_conflicts()
    conflict_ids = sorted({item["rule_id"] for item in conflicts if item["rule_id"]})
    marked = set(ProxyRule.objects.filter(config_status="conflict").values_list("id", flat=True))
    # 只标记启用中的规则；停用的规则保持 disabled
    active_conflict_ids = set(
        ProxyRule.objects.filter(id__in=conflict_ids, is_active=True).values_list("id", flat=True),
    )
    stamp, admin_id = timezone.now(), get_admin_id()
    with transaction.atomic():
        if active_conflict_ids:
            ProxyRule.objects.filter(id__in=active_conflict_ids).update(
                config_status="conflict", updated_by=admin_id, updated_at=stamp,
            )
        recovered = [item for item in marked if item not in conflict_ids]
        if recovered:
            for status_value in ("pending", "disabled"):
                ids = list(
                    ProxyRule.objects.filter(id__in=recovered, config_status="conflict",
                                             is_active=(status_value == "pending")).values_list("id", flat=True),
                )
                if ids:
                    ProxyRule.objects.filter(id__in=ids).update(
                        config_status=status_value, updated_by=admin_id, updated_at=stamp,
                    )
    return conflicts


def same_target_hint(target_host: str, target_port: int | None = None, exclude_id: int | None = None) -> dict | None:
    """与已有规则指向同一目标：只提示、不阻止（同一后端开放多个路径属于正常用法）。"""
    host = str(target_host or "").strip().strip("[]").lower()
    if not host:
        return None
    rows = ProxyRule.objects.filter(target_host__iexact=host)
    if target_port:
        rows = rows.filter(target_port=target_port)
    if exclude_id:
        rows = rows.exclude(pk=exclude_id)
    rule = rows.order_by("id").first()
    if rule is None:
        return None
    return {
        "rule_id": rule.id, "name": rule.name, "access_path": rule.access_path,
        "message": f"与规则「{rule.name}」（{rule.access_path}）指向同一目标",
    }


__all__ = [
    "all_conflicts",
    "check_conflicts",
    "conflict_error",
    "reserved_paths",
    "same_target_hint",
    "sync_conflict_status",
    "validate_path",
]
