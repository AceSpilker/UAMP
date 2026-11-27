"""模型基类：统一的六个基础字段、默认过滤已删除数据的 Manager、逻辑删除、当前管理员。

平台里只有逻辑删除，没有任何物理删除：模型的 delete() 与查询集的 delete() 都被改写成打标记，
默认 Manager 过滤 is_deleted = 0；需要查已删除的数据时显式用 all_objects。
运行账号在数据库层面也没有 DELETE、DROP 权限，这是"不存在物理删除"的第二道保证。
"""
from django.db import models
from django.utils import timezone

from .context import clear_admin_id, get_admin_id, set_admin_id

__all__ = [
    "AllObjectsManager",
    "BaseModel",
    "SoftDeleteManager",
    "SoftDeleteQuerySet",
    "clear_admin_id",
    "deleted_id_field",
    "get_admin_id",
    "set_admin_id",
]


class SoftDeleteQuerySet(models.QuerySet):
    def delete(self):
        """查询集删除 = 批量打删除标记（一条 UPDATE），不产生任何 DELETE 语句。"""
        return self.model.soft_delete_queryset(self)

    def active(self):
        return self.filter(is_deleted=False)


class SoftDeleteManager(models.Manager):
    """默认 Manager：只返回未删除的数据。"""

    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db).filter(is_deleted=False)

    def with_deleted(self):
        """需要连同已删除的数据一起查时使用。"""
        return SoftDeleteQuerySet(self.model, using=self._db)


class AllObjectsManager(models.Manager):
    """不过滤删除标记的 Manager：all_objects。"""

    def get_queryset(self):
        return SoftDeleteQuerySet(self.model, using=self._db)


def deleted_id_field() -> models.BigIntegerField:
    """业务键删除后必须能被再次使用的表多这一列：0 = 未删除，删除时写成本行 id。

    唯一索引写成"业务键 + deleted_id"：未删除的记录 deleted_id = 0，业务键仍然唯一；
    删除后这条记录不再占着那个键。
    """
    return models.BigIntegerField(default=0, db_default=0)


class BaseModel(models.Model):
    # 每张表都带的六个基础字段（access_log 例外：分区表的主键是 (id, request_time)，见其迁移）
    id = models.BigAutoField(primary_key=True)
    created_by = models.BigIntegerField(verbose_name="创建人", default=0, db_default=0)
    created_at = models.DateTimeField(verbose_name="创建时间", auto_now_add=True)
    updated_by = models.BigIntegerField(verbose_name="更新人", default=0, db_default=0)
    updated_at = models.DateTimeField(verbose_name="更新时间", auto_now=True)
    is_deleted = models.BooleanField(verbose_name="已删除", default=False, db_default=False)

    objects = SoftDeleteManager()
    all_objects = AllObjectsManager()

    class Meta:
        abstract = True

    # ---- 保存：创建人与更新人取当前请求的管理员；没有管理员（任务、命令、内部接口）记为 0 ----
    def save(self, *args, **kwargs):
        admin_id = get_admin_id()
        if self._state.adding:
            if not self.created_by:
                self.created_by = admin_id
            self.updated_by = self.created_by
            kwargs.pop("update_fields", None)      # 插入时整行写入
        else:
            self.updated_by = admin_id
            update_fields = kwargs.get("update_fields")
            if update_fields is not None:
                kwargs["update_fields"] = tuple(set(update_fields) | {"updated_by", "updated_at"})
        return super().save(*args, **kwargs)

    # ---- 删除：打标记。deleted_id 写成本行 id 之后，这条记录不再占着"业务键 + deleted_id"的唯一组合 ----
    def delete(self, using=None, keep_parents=False):
        self.is_deleted = True
        fields = ["is_deleted"]
        if self.has_deleted_id():
            self.deleted_id = self.pk
            fields.append("deleted_id")
        self.save(using=using, update_fields=fields)

    @classmethod
    def has_deleted_id(cls) -> bool:
        return any(field.name == "deleted_id" for field in cls._meta.fields)

    @classmethod
    def soft_delete_queryset(cls, queryset):
        """给一批行打删除标记。只动未删除的行；updated_at 取传入的北京时间而不是 NOW()。"""
        values = {
            "is_deleted": True,
            "updated_by": get_admin_id(),
            "updated_at": timezone.now(),
        }
        if cls.has_deleted_id():
            values["deleted_id"] = models.F("id")
        return queryset.filter(is_deleted=False).update(**values)
