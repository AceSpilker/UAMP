"""请求级线程上下文：链路标识与当前管理员。请求结束（或任务结束）时由最外层中间件清空。"""
import threading
import uuid

_local = threading.local()


def new_trace_id() -> str:
    return uuid.uuid4().hex


def get_trace_id() -> str:
    return getattr(_local, "trace_id", "")


def set_trace_id(value: str | None) -> str:
    _local.trace_id = value or new_trace_id()
    return _local.trace_id


def clear_trace_id() -> None:
    _local.trace_id = ""


def get_admin_id() -> int:
    """当前请求的管理员 id；Celery 任务、管理命令里没有管理员，返回 0。"""
    return int(getattr(_local, "admin_id", 0) or 0)


def set_admin_id(admin_id) -> None:
    _local.admin_id = int(admin_id) if admin_id else 0


def clear_admin_id() -> None:
    _local.admin_id = 0


def clear_context() -> None:
    clear_trace_id()
    clear_admin_id()
