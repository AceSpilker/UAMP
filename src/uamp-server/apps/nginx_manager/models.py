"""配置历史（nginx_config_history）："配置发布记录"与"配置历史版本"是同一张表的两个视图。

- 发布记录列出全部尝试（含失败）；历史版本只列 status = success 且不是当前版本的记录，供回滚选择。
- 最近 200 个版本之外的记录由清理任务打删除标记。
"""
from django.db import models

from common.models import BaseModel

STATUS_SUCCESS = "success"
STATUS_FAILED = "failed"
STATUS_ROLLED_BACK = "rolled_back"

TRIGGER_MANUAL = "manual"
TRIGGER_ROLLBACK = "rollback"


class ConfigHistory(BaseModel):
    version_no = models.IntegerField("发布序号", unique=True)             # 单调递增；失败的尝试同样占用序号
    content = models.TextField("配置片段全文")
    content_hash = models.CharField("内容哈希", max_length=64)             # 片段内容的 SHA-256，用于漂移检测
    # 生成时规则集的指纹，用于判断是否存在待发布变更
    rules_hash = models.CharField("规则指纹", max_length=64)
    rule_count = models.IntegerField("参与生成的规则数", default=0)
    status = models.CharField("状态", max_length=16)                       # success / failed / rolled_back
    is_current = models.BooleanField("当前生效版本", default=False)
    trigger_type = models.CharField("触发方式", max_length=16)             # manual / rollback
    validation_output = models.TextField("校验输出", null=True, blank=True)  # 失败时含文件与行号
    error_message = models.TextField("失败原因", null=True, blank=True)
    steps = models.JSONField("分步结果", null=True, blank=True)            # Agent 返回的分步结果与耗时
    duration_ms = models.IntegerField("发布总耗时", null=True, blank=True)
    published_at = models.DateTimeField("发布成功时间", null=True, blank=True)
    rollback_to_id = models.BigIntegerField("回滚来源版本", null=True, blank=True)

    class Meta:
        db_table = "nginx_config_history"
        ordering = ["-version_no"]
        indexes = [models.Index(fields=["is_current"], name="idx_config_history_current")]

    def __str__(self):
        return f"v{self.version_no}({self.status})"
