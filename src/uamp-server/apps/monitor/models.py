"""健康检查记录（app_health_check）：逐次检查的明细；应用表上另存最近一次的摘要。"""
from django.db import models

from common.models import BaseModel

STATUS_HEALTHY = "healthy"
STATUS_UNHEALTHY = "unhealthy"


class HealthCheck(BaseModel):
    application = models.ForeignKey(
        "application.Application", on_delete=models.DO_NOTHING, db_constraint=False, related_name="health_checks",
    )
    status = models.CharField("状态", max_length=16)                        # healthy / unhealthy
    http_status = models.IntegerField("响应状态码", null=True, blank=True)   # 连接失败或超时为空
    latency_ms = models.IntegerField("响应耗时（毫秒）", null=True, blank=True)
    error = models.CharField("异常信息", max_length=512, null=True, blank=True)
    checked_at = models.DateTimeField("检查时间")

    class Meta:
        db_table = "app_health_check"
        ordering = ["-checked_at", "-id"]
        indexes = [models.Index(fields=["application", "checked_at"], name="idx_health_app_time")]

    def __str__(self):
        return f"app {self.application_id} {self.status} @ {self.checked_at}"
