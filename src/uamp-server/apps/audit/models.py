"""访问日志（按月分区）、操作日志、访问日志采集位点。

三个表都带六个基础字段：created_by、updated_by 在采集任务写入时为 0。
只有逻辑删除：保留期到了以后由清理任务打删除标记，行一直留在表里。
"""
from django.db import models

from common.models import BaseModel

# 访问结果
RESULT_ALLOW = "allow"
RESULT_UNAUTHORIZED = "unauthorized"
RESULT_FORBIDDEN = "forbidden"
RESULT_ERROR = "error"


class AccessLog(BaseModel):
    """访问日志：由 Nginx 产生、采集任务入库。按 request_time 按月分区（见迁移 0002）。

    分区表的主键是 (id, request_time)：迁移 0002 用 RunSQL 改造，模型里仍然以 id 为主键访问。
    """

    request_time = models.DateTimeField("请求时间")                         # 分区键
    session_id = models.BigIntegerField("授权会话 id", null=True, blank=True)   # 鉴权未通过的请求为空
    code_id = models.BigIntegerField("授权码 id", null=True, blank=True)
    application_id = models.BigIntegerField("应用 id", null=True, blank=True)
    app_code = models.CharField("应用编码", max_length=64, null=True, blank=True)   # 冗余编码，应用删除后仍可读
    method = models.CharField("请求方法", max_length=10)
    path = models.CharField("请求路径与查询串", max_length=2048)
    status_code = models.IntegerField("HTTP 状态码")
    request_ms = models.IntegerField("请求耗时（毫秒）")
    ip = models.CharField("来源 IP", max_length=64)
    user_agent = models.CharField("浏览器信息", max_length=512, null=True, blank=True)
    result = models.CharField("访问结果", max_length=16)                    # allow / unauthorized / forbidden / error

    class Meta:
        db_table = "access_log"
        indexes = [
            models.Index(fields=["application_id", "request_time"], name="idx_access_log_app"),
            models.Index(fields=["session_id"], name="idx_access_log_session"),
            models.Index(fields=["status_code", "request_time"], name="idx_access_log_status"),
            models.Index(fields=["ip", "request_time"], name="idx_access_log_ip"),
        ]

    def save(self, *args, **kwargs):                  # 只追加：采集任务用 bulk_create，不走 save
        raise NotImplementedError("访问日志只追加，请使用 bulk_create")

    def delete(self, *args, **kwargs):                # 只有清理任务打标记（批量 UPDATE）
        raise NotImplementedError("访问日志不做物理删除")


class OperationLog(BaseModel):
    admin_id = models.BigIntegerField("操作管理员", null=True, blank=True)   # 匿名操作（登录失败）为空
    username = models.CharField("操作管理员用户名", max_length=64, blank=True, default="")   # 冗余用户名
    module = models.CharField("模块", max_length=32)                        # app / auth / proxy / nginx / system …
    action = models.CharField("操作标识", max_length=64)                    # 如 app.create、nginx.publish
    target_type = models.CharField("操作对象类型", max_length=64, null=True, blank=True)
    target_id = models.CharField("操作对象 id", max_length=64, null=True, blank=True)
    description = models.CharField("操作描述", max_length=512, blank=True, default="")
    method = models.CharField("请求方法", max_length=10, blank=True, default="")
    path = models.CharField("请求路径", max_length=512, blank=True, default="")
    params = models.TextField("脱敏后的请求参数", null=True, blank=True)
    result = models.CharField("结果", max_length=16)                        # success / failed
    status_code = models.IntegerField("响应状态码", default=0)
    error_message = models.CharField("失败原因", max_length=512, null=True, blank=True)
    ip = models.CharField("来源 IP", max_length=64, blank=True, default="")
    duration_ms = models.IntegerField("耗时", null=True, blank=True)
    trace_id = models.CharField("链路标识", max_length=32, blank=True, default="")

    class Meta:
        db_table = "operation_log"
        ordering = ["-created_at", "-id"]
        indexes = [
            models.Index(fields=["created_at"], name="idx_operation_log_time"),
            models.Index(fields=["admin_id", "created_at"], name="idx_operation_log_admin"),
        ]


class Checkpoint(BaseModel):
    """访问日志采集任务的进度，目前只有 access_log 一行。位点是权威数据，必须放在数据库里。"""

    name = models.CharField("位点名", max_length=64, unique=True)
    file_ident = models.CharField("日志文件标识", max_length=128)            # 设备号 + inode；日志轮转后随之变化
    file_offset = models.BigIntegerField("已入库的字节偏移", default=0)

    class Meta:
        db_table = "audit_checkpoint"

    def __str__(self):
        return f"{self.name}@{self.file_ident}:{self.file_offset}"
