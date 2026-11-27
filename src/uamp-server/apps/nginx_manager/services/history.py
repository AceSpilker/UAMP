"""配置历史：发布记录与历史版本（同一张表的两个视图）、版本号分配、版本对比、操作人名称。

- 发布记录列出全部尝试（含失败）；历史版本只列 status = success 且不是当前版本的记录，供回滚选择。
- version_no 单调递增，失败的尝试同样占用序号；已打删除标记的记录仍然占着它的序号，分配时要算进去。
"""
from __future__ import annotations

import datetime
import logging

from django.db import transaction
from django.db.models import Func, IntegerField, Max, QuerySet
from django.utils import timezone

from apps.proxy.services import compute_changes
from common.context import get_admin_id
from common.exceptions.errors import NOT_FOUND, BizError, param_error

from ..models import STATUS_ROLLED_BACK, ConfigHistory
from ..serializers import HistoryItemSerializer, failure_message, is_rolled_back

logger = logging.getLogger("uamp.nginx")
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def with_content_size(queryset: QuerySet) -> QuerySet:
    """给查询加上 content_size（片段的字节数），列表不必取回 content。

    这里不能用 models.Length：它在 MySQL 上是 CHAR_LENGTH（字符数），而片段里有中文注释，字节数不等于字符数。
    """
    return queryset.annotate(content_size=Func("content", function="LENGTH", output_field=IntegerField()))


def listing_queryset() -> QuerySet:
    return with_content_size(ConfigHistory.objects).defer("content").order_by("-version_no")


def current_version() -> ConfigHistory | None:
    """当前生效版本（is_current = True 的那条成功记录）。"""
    return ConfigHistory.objects.filter(is_current=True).order_by("-version_no").first()


def next_version_no() -> int:
    """下一个发布序号。连同已删除的记录一起取最大值：它们的序号仍然被唯一索引占着。"""
    top = ConfigHistory.all_objects.aggregate(top=Max("version_no"))["top"]
    return int(top or 0) + 1


def get_history(pk: int) -> ConfigHistory:
    item = ConfigHistory.objects.filter(pk=pk).first()
    if item is None:
        raise BizError(NOT_FOUND, detail=f"版本记录 #{pk} 不存在") from None
    return item


def _time_param(params, name: str) -> datetime.datetime | None:
    raw = str(params.get(name) or "").strip()
    if not raw:
        return None
    try:
        return datetime.datetime.strptime(raw, DATETIME_FORMAT)
    except ValueError:
        raise param_error(name, "时间格式须为 YYYY-MM-DD HH:mm:ss") from None


def history_queryset(params) -> QuerySet:
    """发布记录的筛选：status、trigger_type、start_time / end_time（按创建时间）、created_by（管理员 id）。"""
    queryset = listing_queryset()
    for name in ("status", "trigger_type"):
        value = str(params.get(name) or "").strip()
        if value:
            queryset = queryset.filter(**{name: value})
    start, end = _time_param(params, "start_time"), _time_param(params, "end_time")
    if start is not None:
        queryset = queryset.filter(created_at__gte=start)
    if end is not None:
        queryset = queryset.filter(created_at__lte=end)
    raw = str(params.get("created_by") or "").strip()
    if raw:
        try:
            admin_id = int(raw)
        except ValueError:
            raise param_error("created_by", "操作人必须是管理员 id（整数）") from None
        queryset = queryset.filter(created_by=admin_id)
    return queryset


def admin_names(ids) -> dict[int, str]:
    """管理员 id → 显示名称，用于 created_by_name 与发布人。

    管理员属于认证授权组：只调用它的服务 admin_names(ids)。这个服务不存在或出错时返回空映射，
    对应的名称显示为 null，不影响其余数据。
    """
    wanted = {int(item) for item in (ids or ()) if item}
    if not wanted:
        return {}
    try:
        from apps.admin_user.services import admin_names as lookup  # 认证授权组提供

        result = lookup(wanted)
    except ImportError:
        return {}
    except Exception as exc:
        logger.warning("读取管理员名称失败: %s", exc)
        return {}
    return {int(key): str(value) for key, value in (result or {}).items()}


def history_rows(items, *, full: bool = False) -> list[dict]:
    """HistoryItem[]。full = True 时（详情）带上 content。"""
    items = list(items)
    names = admin_names([item.created_by for item in items])
    data = HistoryItemSerializer(items, many=True, context={"names": names}).data
    if full:
        for row, item in zip(data, items, strict=True):
            row["content"] = item.content
    return data


def history_detail(item: ConfigHistory) -> dict:
    return history_rows([item], full=True)[0]


def history_diff(item: ConfigHistory, against_id: int | None = None) -> dict:
    """与另一个版本按规则粒度对比：{from: {id, version_no}, to: {id, version_no}, changes}。

    against 不传时与当前生效版本比（最常见：某个历史版本和线上有什么差别）。
    """
    against = get_history(against_id) if against_id else current_version()
    if against is None:
        raise param_error("against", "没有可对比的版本，请指定 against")
    return {
        "from": {"id": against.pk, "version_no": against.version_no},
        "to": {"id": item.pk, "version_no": item.version_no},
        "changes": compute_changes(against.content, item.content),
    }


def recent_publishes(limit: int = 5) -> list[dict]:
    """最近的发布记录（工作台用）：HistoryItem[]，含失败的尝试。"""
    return history_rows(listing_queryset()[: max(1, int(limit))])


def create_record(**fields) -> ConfigHistory:
    """写一条配置历史。创建人由模型基类取当前管理员。"""
    with transaction.atomic():
        return ConfigHistory.objects.create(**fields)


def set_current(history: ConfigHistory, *, replaced_by_rollback: bool) -> None:
    """把一条记录置为当前生效版本，同一条事务里撤掉原来的当前版本。

    replaced_by_rollback = True（回滚）时，原来的当前版本改记为"已被回滚替代"——它刚被管理员明确否定，
    不应再出现在可回滚的列表里。普通发布时原来的版本保持 success，仍然可以回滚过去。
    """
    stamp = {"updated_by": get_admin_id(), "updated_at": timezone.now()}
    with transaction.atomic():
        previous = ConfigHistory.objects.filter(is_current=True).exclude(pk=history.pk)
        extra = {"status": STATUS_ROLLED_BACK} if replaced_by_rollback else {}
        previous.update(is_current=False, **extra, **stamp)
        ConfigHistory.objects.filter(pk=history.pk).update(is_current=True, **stamp)
    history.is_current = True


def result_data(history: ConfigHistory) -> dict:
    """PublishResult：版本记录 id、序号、内容哈希、状态、耗时、是否触发过回滚、分步结果、回滚来源版本。"""
    return {
        "version_id": history.pk,
        "version_no": history.version_no,
        "content_hash": history.content_hash,
        "status": history.status,
        "duration_ms": history.duration_ms,
        "rolled_back": is_rolled_back(history),
        "steps": list(history.steps) if isinstance(history.steps, list) else [],
        "rollback_to_id": history.rollback_to_id,
    }


def publisher_name(history: ConfigHistory | None) -> str | None:
    """状态页里的发布人：管理员显示名称；系统操作（created_by = 0）记为"系统"。"""
    if history is None:
        return None
    if not history.created_by:
        return "系统"
    return admin_names([history.created_by]).get(history.created_by)


__all__ = [
    "admin_names",
    "create_record",
    "current_version",
    "failure_message",
    "get_history",
    "history_detail",
    "history_diff",
    "history_queryset",
    "history_rows",
    "is_rolled_back",
    "listing_queryset",
    "next_version_no",
    "publisher_name",
    "recent_publishes",
    "result_data",
    "set_current",
    "with_content_size",
]
