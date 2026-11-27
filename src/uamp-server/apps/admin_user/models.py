"""管理员、角色、管理员角色关联。

管理员模型扩展自 AbstractUser，对应表 sys_admin；Django 自带的分组与权限明细表不使用
（权限点以 JSON 数组直接存在角色上）。管理员不提供删除：只停用，标记永远为 0。
"""
from django.contrib.auth.models import AbstractUser, UserManager
from django.db import models

from common.models import BaseModel, deleted_id_field


class Admin(AbstractUser, BaseModel):
    # 用不到的 Django 自带字段与关联：去掉，表里不留这些列
    first_name = None
    last_name = None
    groups = None
    user_permissions = None

    username = models.CharField("登录名", max_length=64, unique=True)      # 不区分大小写，保存为小写
    display_name = models.CharField("显示名称", max_length=64)
    email = models.EmailField("邮箱", max_length=128, blank=True, default="")
    phone = models.CharField("手机号", max_length=32, blank=True, default="")
    last_login_ip = models.CharField("最近登录 IP", max_length=64, blank=True, default="")
    last_login_at = models.DateTimeField("最近登录时间", null=True, blank=True)

    objects = UserManager()                                   # 管理员不删除：不过滤删除标记

    USERNAME_FIELD = "username"
    REQUIRED_FIELDS = ["display_name"]

    class Meta:
        db_table = "sys_admin"

    def __str__(self):
        return self.username

    @property
    def role_codes(self) -> list[str]:
        from .services.roles import admin_role_codes

        return admin_role_codes(self.pk)

    @property
    def permission_codes(self) -> list[str]:
        """所属角色的权限点并集（支持通配）。每次请求时从缓存读取；角色保存时主动失效。"""
        from .services.permissions import get_permission_codes

        return get_permission_codes(self.pk)

    def save(self, *args, **kwargs):
        self.username = (self.username or "").strip().lower()
        if not self.display_name:
            self.display_name = self.username
        super().save(*args, **kwargs)


class Role(BaseModel):
    code = models.CharField("角色编码", max_length=64, unique=True)        # 创建后不可修改，删除后仍然占用
    name = models.CharField("角色名称", max_length=64)
    description = models.CharField("说明", max_length=255, blank=True, default="")
    # 如 ["app:*", "nginx:config:view"]，["*"] 表示全部
    permissions = models.JSONField("权限点数组", default=list)
    is_builtin = models.BooleanField("内置角色", default=False)             # 内置角色不可删除
    sort = models.IntegerField("排序", default=0)

    class Meta:
        db_table = "sys_role"
        ordering = ["sort", "id"]

    def __str__(self):
        return f"{self.code}({self.name})"


class AdminRole(BaseModel):
    admin = models.ForeignKey(Admin, on_delete=models.DO_NOTHING, db_constraint=False, related_name="role_links")
    role = models.ForeignKey(Role, on_delete=models.DO_NOTHING, db_constraint=False, related_name="admin_links")
    deleted_id = deleted_id_field()

    class Meta:
        db_table = "sys_admin_role"
        constraints = [
            models.UniqueConstraint(fields=["admin_id", "role_id", "deleted_id"], name="uk_admin_role"),
        ]
        indexes = [models.Index(fields=["role_id"], name="idx_admin_role_role")]

    def __str__(self):
        return f"{self.admin_id}->{self.role_id}"
