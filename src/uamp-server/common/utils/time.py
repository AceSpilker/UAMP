"""时间工具：全平台统一北京时间（东八区），不带时区信息。

业务代码取当前时间一律用 now()（即 django.utils.timezone.now()），不要用 datetime.utcnow()：
带时区的时间与库里不带时区的时间不能比较，Django 会直接抛 TypeError。
"""
from __future__ import annotations

import datetime

from django.utils import timezone

DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"


def now() -> datetime.datetime:
    return timezone.now()


def format_dt(value: datetime.datetime | None) -> str | None:
    return value.strftime(DATETIME_FORMAT) if value else None


def parse_dt(value) -> datetime.datetime | None:
    """解析接口入参里的时间：只接受 YYYY-MM-DD HH:mm:ss（北京时间）。"""
    if value is None or value == "":
        return None
    if isinstance(value, datetime.datetime):
        return value
    try:
        return datetime.datetime.strptime(str(value).strip(), DATETIME_FORMAT)
    except ValueError:
        from ..exceptions.errors import param_error

        raise param_error("time", "时间格式须为 YYYY-MM-DD HH:mm:ss") from None


def day_start(value: datetime.datetime) -> datetime.datetime:
    return value.replace(hour=0, minute=0, second=0, microsecond=0)


def month_start(value: datetime.datetime) -> datetime.datetime:
    return value.replace(day=1, hour=0, minute=0, second=0, microsecond=0)


def next_month(value: datetime.datetime) -> datetime.datetime:
    if value.month == 12:
        return value.replace(year=value.year + 1, month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
    return value.replace(month=value.month + 1, day=1, hour=0, minute=0, second=0, microsecond=0)


def to_beijing(value: datetime.datetime) -> datetime.datetime:
    """带时区的时间（目前只有采集 Nginx 访问日志时会遇到）换算成北京时间并去掉时区信息。"""
    if value.tzinfo is None:
        return value
    import zoneinfo

    return value.astimezone(zoneinfo.ZoneInfo("Asia/Shanghai")).replace(tzinfo=None)


def parse_iso8601(value: str) -> datetime.datetime | None:
    """解析 Nginx 日志里的 $time_iso8601（如 2026-11-26T09:41:12+08:00），按日志自带的偏移换算成北京时间。"""
    text = (value or "").strip()
    if not text:
        return None
    try:
        parsed = datetime.datetime.fromisoformat(text)
    except ValueError:
        if text.endswith("Z"):
            try:
                parsed = datetime.datetime.fromisoformat(text[:-1]).replace(tzinfo=datetime.timezone.utc)
            except ValueError:
                return None
        else:
            return None
    return to_beijing(parsed)
