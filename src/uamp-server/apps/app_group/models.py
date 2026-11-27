"""应用分组（app_group）：只用于后台管理与门户展示，不参与权限判断。"""
from django.db import models

from common.models import BaseModel


class AppGroup(BaseModel):
    code = models.CharField("分组编码", max_length=64, unique=True)        # 创建后不可修改，删除后仍然占用
    name = models.CharField("分组名称", max_length=64)
    icon = models.CharField("图标", max_length=256, null=True, blank=True)
    description = models.CharField("说明", max_length=255, null=True, blank=True)
    sort = models.IntegerField("排序", default=0)                           # 越小越靠前
    is_active = models.BooleanField("启用", default=True)                   # 停用后门户中隐藏，其下应用归入"其他应用"
    is_builtin = models.BooleanField("内置分组", default=False)             # 内置分组不可删除

    class Meta:
        db_table = "app_group"
        ordering = ["sort", "id"]

    def __str__(self):
        return f"{self.code}({self.name})"
