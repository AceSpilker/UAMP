"""代理规则（nginx_proxy_rule）：应用"怎么访问"——访问路径 → 目标服务。

转发相关字段只存放在这张表；应用表只存业务属性。新增应用时两部分一起填写，保存时同时创建应用与主规则。
不建数据库级外键：关联关系在应用层维护并加索引。
"""
from django.db import models

from common.models import BaseModel, deleted_id_field


class ProxyRule(BaseModel):
    name = models.CharField("规则名称", max_length=128)
    application = models.ForeignKey(
        "application.Application", verbose_name="关联应用",
        on_delete=models.DO_NOTHING, db_constraint=False, related_name="rules",
    )
    access_path = models.CharField("统一访问路径", max_length=128)         # 如 /data；未启用的规则同样占用路径
    deleted_id = deleted_id_field()                                        # 删除后写成本行 id，路径可以给新的规则使用
    is_primary = models.BooleanField("应用的主规则", default=False)         # 决定应用在门户中的访问地址
    target_scheme = models.CharField("目标协议", max_length=8)              # http / https
    target_host = models.CharField("目标地址", max_length=255)              # IPv4、域名或方括号 IPv6
    target_port = models.PositiveSmallIntegerField("目标端口")              # 1–65535
    target_path = models.CharField("目标服务路径", max_length=256, default="/")   # 仅剥离模式生效
    path_mode = models.CharField("转发模式", max_length=16, default="strip")      # keep 保留前缀 / strip 剥离前缀
    enable_websocket = models.BooleanField("透传 WebSocket", default=False)
    host_header_mode = models.CharField("Host 头", max_length=16, default="platform")   # platform / upstream
    rewrite_cookie_path = models.BooleanField("改写上游 Cookie 路径", default=True)
    connect_timeout = models.IntegerField("连接超时（秒）", default=5)
    read_timeout = models.IntegerField("读超时（秒）", default=60)
    send_timeout = models.IntegerField("写超时（秒）", default=60)
    extra_headers = models.JSONField("附加请求头", default=list, blank=True)   # [{"name","value"}]
    is_active = models.BooleanField("启用", default=True)                    # 关 → 不生成对应的 location
    # pending / published / conflict / disabled
    config_status = models.CharField("配置同步状态", max_length=16, default="pending")
    remark = models.CharField("备注", max_length=255, null=True, blank=True)

    class Meta:
        db_table = "nginx_proxy_rule"
        ordering = ["access_path", "id"]
        constraints = [
            models.UniqueConstraint(fields=["access_path", "deleted_id"], name="uk_proxy_rule_path"),
        ]
        indexes = [
            models.Index(fields=["application"], name="idx_proxy_rule_app"),
            models.Index(fields=["is_active"], name="idx_proxy_rule_active"),
        ]

    def __str__(self):
        return f"{self.access_path} -> {self.target_scheme}://{self.target_host}:{self.target_port}"

    @property
    def target(self) -> str:
        return f"{self.target_scheme}://{self.target_host}:{self.target_port}"
