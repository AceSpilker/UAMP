"""应用（app_application）：应用"是什么"。应用"怎么访问"由代理规则表描述，"谁能访问"由授权码与应用的关联描述。"""
from django.db import models

from common.models import BaseModel


class Application(BaseModel):
    code = models.CharField("应用编码", max_length=64, unique=True)        # 创建后不可修改
    name = models.CharField("应用名称", max_length=128)
    icon = models.TextField("图标", null=True, blank=True)                  # base64 data URL：data:image/png;base64,…
    icon_source = models.CharField("图标来源", max_length=16, null=True, blank=True)   # auto / manual；空 = 还没有图标
    icon_source_url = models.CharField("图标来源地址", max_length=512, null=True, blank=True)
    icon_hash = models.CharField("图标内容哈希", max_length=64, null=True, blank=True)  # SHA-256，用于判断有没有变化
    icon_checked_at = models.DateTimeField("最近探测时间", null=True, blank=True)
    # ok / unchanged / not_found / invalid / unreachable
    icon_status = models.CharField("最近探测结果", max_length=16, null=True, blank=True)
    icon_error = models.CharField("探测失败原因", max_length=256, null=True, blank=True)
    icon_auto_refresh = models.BooleanField("图标变化时自动更新", default=True)
    description = models.CharField("应用描述", max_length=512, null=True, blank=True)
    group = models.ForeignKey(
        "app_group.AppGroup", verbose_name="所属分组", null=True, blank=True,
        on_delete=models.DO_NOTHING, db_constraint=False, related_name="applications",
    )
    sort = models.IntegerField("组内排序", default=0)
    is_active = models.BooleanField("启用", default=True)
    show_in_portal = models.BooleanField("显示在门户菜单", default=True)
    health_enabled = models.BooleanField("参与健康检查", default=True)
    health_path = models.CharField("健康检查路径", max_length=256, default="/")
    # 健康摘要直接放在应用表上：列表与工作台一次查询即可展示，逐次明细在 app_health_check
    # unknown / checking / healthy / unhealthy
    health_status = models.CharField("健康状态", max_length=16, default="unknown")
    last_check_at = models.DateTimeField("最近检查时间", null=True, blank=True)
    last_http_status = models.IntegerField("最近状态码", null=True, blank=True)
    last_latency_ms = models.IntegerField("最近响应耗时", null=True, blank=True)
    last_error = models.CharField("最近异常信息", max_length=512, null=True, blank=True)
    failed_count = models.IntegerField("连续失败次数", default=0)

    class Meta:
        db_table = "app_application"
        ordering = ["sort", "id"]
        indexes = [
            models.Index(fields=["group"], name="idx_application_group"),
            models.Index(fields=["is_active"], name="idx_application_active"),
        ]

    def __str__(self):
        return f"{self.code}({self.name})"
