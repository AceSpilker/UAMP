"""日志：输出到标准输出，生产为 JSON，每条带 trace_id。应用不写自己的日志文件。"""
import json
import logging

from django.utils import timezone

from .context import get_trace_id


class TraceIdFilter(logging.Filter):
    """把当前线程的 trace_id 挂到每条日志记录上。"""

    def filter(self, record: logging.LogRecord) -> bool:
        if not getattr(record, "trace_id", ""):
            record.trace_id = get_trace_id()
        return True


class JsonFormatter(logging.Formatter):
    """一行一条 JSON：时间（北京时间）、级别、模块、trace_id、消息，可附加上下文字段。"""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "time": timezone.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3],
            "level": record.levelname,
            "logger": record.name,
            "trace_id": getattr(record, "trace_id", ""),
            "message": record.getMessage(),
        }
        extra = getattr(record, "context", None)
        if isinstance(extra, dict):
            payload.update(extra)
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False, default=str)


def log_event(logger: logging.Logger, level: int, message: str, **context) -> None:
    """带上下文字段记一条日志：logger, logging.INFO, "发布完成", version_no=24, duration_ms=1640。"""
    logger.log(level, message, extra={"context": context})
