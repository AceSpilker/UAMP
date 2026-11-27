"""授权码、授权码与应用关联、授权码使用记录。

凭据类数据只存哈希：授权码存 HMAC-SHA256 摘要，明文只在生成、重新生成、重新签发的响应里返回一次。
"已过期""已达上限"不落库，由 expire_at 与 usage_count 实时计算。
"""
from django.db import models

from common.models import BaseModel, deleted_id_field

KIND_GENERATED = 0
KIND_CUSTOM = 1

# 存储的状态只有三种；"已过期"与"已达上限"由有效期和使用次数实时计算
STATUS_PENDING = 0
STATUS_ACTIVE = 1
STATUS_DISABLED = 2


class AuthCode(BaseModel):
    name = models.CharField("授权码名称", max_length=128)
    code_hash = models.CharField("授权码摘要", max_length=64, unique=True)   # HMAC-SHA256，验证时按此等值查询
    code_kind = models.SmallIntegerField("生成方式", default=KIND_GENERATED)   # 0 系统生成 / 1 自定义
    code_hint = models.CharField("掩码", max_length=8)                      # 列表展示用
    prefix = models.CharField("前缀", max_length=8, null=True, blank=True)   # 系统生成时使用的前缀
    remark = models.CharField("备注", max_length=512, null=True, blank=True)
    status = models.SmallIntegerField("状态", default=STATUS_PENDING)        # 0 待启用 / 1 正常 / 2 已禁用
    start_at = models.DateTimeField("开始生效时间", null=True, blank=True)   # 空 = 立即生效
    expire_at = models.DateTimeField("结束有效时间", null=True, blank=True)  # 空 = 永久有效
    max_usage = models.IntegerField("最大使用次数", default=0)               # 0 = 不限
    usage_count = models.IntegerField("累计成功验证次数", default=0)
    max_concurrent_sessions = models.IntegerField("最大并发会话数", default=0)   # 0 = 不限
    session_duration_minutes = models.IntegerField("会话时长（分钟）", default=10080)

    class Meta:
        db_table = "auth_code"
        ordering = ["-id"]
        indexes = [
            models.Index(fields=["status"], name="idx_auth_code_status"),
            models.Index(fields=["expire_at"], name="idx_auth_code_expire"),
            models.Index(fields=["code_hint"], name="idx_auth_code_hint"),
        ]

    def __str__(self):
        return f"{self.name}({self.code_hint})"

    @property
    def kind(self) -> str:
        return "custom" if self.code_kind == KIND_CUSTOM else "generated"


class AuthCodeApplication(BaseModel):
    code = models.ForeignKey(AuthCode, on_delete=models.DO_NOTHING, db_constraint=False, related_name="app_links")
    application = models.ForeignKey(
        "application.Application", on_delete=models.DO_NOTHING, db_constraint=False, related_name="code_links",
    )
    deleted_id = deleted_id_field()

    class Meta:
        db_table = "auth_code_application"
        constraints = [
            models.UniqueConstraint(fields=["code_id", "application_id", "deleted_id"], name="uk_code_app"),
        ]
        indexes = [models.Index(fields=["application"], name="idx_code_app_app")]

    def __str__(self):
        return f"code {self.code_id} -> app {self.application_id}"


class AuthCodeUsage(BaseModel):
    code = models.ForeignKey(AuthCode, null=True, blank=True, on_delete=models.DO_NOTHING, db_constraint=False,
                             related_name="usages")                           # 验证的授权码不存在时为空
    code_hint = models.CharField("授权码掩码", max_length=8)
    result = models.CharField("结果", max_length=16)                        # success / failed
    reason = models.CharField("失败原因码", max_length=32, null=True, blank=True)   # 对应业务错误码
    ip = models.CharField("来源 IP", max_length=64)
    user_agent = models.CharField("浏览器信息", max_length=512, blank=True, default="")
    device = models.CharField("设备摘要", max_length=128, blank=True, default="")
    session_id = models.BigIntegerField("关联会话", null=True, blank=True)   # 验证成功时创建的会话 id

    class Meta:
        db_table = "auth_code_usage"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["created_at"], name="idx_code_usage_time"),
            models.Index(fields=["code", "created_at"], name="idx_code_usage_code"),
            models.Index(fields=["ip"], name="idx_code_usage_ip"),
        ]
