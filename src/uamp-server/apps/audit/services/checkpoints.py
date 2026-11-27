"""访问日志采集位点：只存在数据库里，是采集任务的权威进度。

共享的 Redis 随时可能淘汰键，位点一丢日志就会重复入库或漏采，所以这里不经过 Redis。
"""
from __future__ import annotations

from ..models import Checkpoint

ACCESS_LOG_CHECKPOINT = "access_log"


def get_checkpoint(name: str = ACCESS_LOG_CHECKPOINT) -> Checkpoint:
    """取出位点行；第一次运行时创建（文件标识为空、偏移为 0）。"""
    checkpoint, _created = Checkpoint.objects.get_or_create(name=name, defaults={"file_ident": "", "file_offset": 0})
    return checkpoint


def lock_checkpoint(name: str = ACCESS_LOG_CHECKPOINT) -> Checkpoint:
    """在事务里锁定位点行并取回它：并发的采集任务因此排队执行，读到的都是前一个提交之后的位点。"""
    checkpoint, _created = Checkpoint.objects.select_for_update().get_or_create(
        name=name, defaults={"file_ident": "", "file_offset": 0},
    )
    return checkpoint


def advance_checkpoint(checkpoint: Checkpoint, file_ident: str, file_offset: int) -> None:
    """位点前移。必须和这一批日志的写入在同一个事务里调用：提交成功位点才前移，回滚则位点不动。"""
    checkpoint.file_ident = file_ident
    checkpoint.file_offset = file_offset
    checkpoint.save(update_fields=["file_ident", "file_offset"])


__all__ = ["ACCESS_LOG_CHECKPOINT", "advance_checkpoint", "get_checkpoint", "lock_checkpoint"]
