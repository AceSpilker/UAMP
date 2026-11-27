"""系统参数（sys_config）：可在线调整的业务参数。部署相关与敏感项走环境变量，不在这里。"""
from django.db import models

from common.models import BaseModel, deleted_id_field


class Config(BaseModel):
    config_key = models.CharField("参数名", max_length=128)
    config_value = models.TextField("参数值")
    value_type = models.CharField("类型", max_length=16)           # string / int / bool / json
    # platform / session / authcode / security / nginx / log / health / app / system
    group = models.CharField("分组", max_length=32)
    label = models.CharField("显示名", max_length=128)
    description = models.CharField("说明", max_length=255, blank=True, default="")
    is_builtin = models.BooleanField("内置参数", default=False)     # 内置参数不可删除
    is_readonly = models.BooleanField("只读", default=False)
    sort = models.IntegerField("排序", default=0)
    deleted_id = deleted_id_field()

    class Meta:
        db_table = "sys_config"
        ordering = ["group", "sort", "id"]
        constraints = [
            models.UniqueConstraint(fields=["config_key", "deleted_id"], name="uk_config_key"),
        ]

    def __str__(self):
        return self.config_key
