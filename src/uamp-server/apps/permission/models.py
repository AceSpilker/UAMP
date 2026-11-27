"""授权会话（auth_session）：验证成功后创建，是会话的权威数据；Redis 里的只是热数据。

浏览器 Cookie 中的明文令牌不落库，只保存它的 HMAC 摘要（token_hash）。
"""
from django.db import models

from common.models import BaseModel

STATUS_ACTIVE = "active"
STATUS_ENDED = "ended"
STATUS_REVOKED = "revoked"
STATUS_EXPIRED = "expired"

# 结束原因
REASON_LOGOUT = "LOGOUT"
REASON_EXPIRED = "EXPIRED"
REASON_CODE_DISABLED = "CODE_DISABLED"
REASON_CODE_EXPIRED = "CODE_EXPIRED"
REASON_CODE_REISSUED = "CODE_REISSUED"
REASON_CODE_DELETED = "CODE_DELETED"
REASON_REVOKED_BY_ADMIN = "REVOKED_BY_ADMIN"


class AuthSession(BaseModel):
    token_hash = models.CharField("会话令牌摘要", max_length=64, unique=True)
    code_id = models.BigIntegerField("所属授权码")
    duration_minutes = models.IntegerField("会话时长（分钟）")              # 登录时取自授权码并固定
    status = models.CharField("状态", max_length=16, default=STATUS_ACTIVE)   # active / ended / revoked / expired
    ip = models.CharField("来源 IP", max_length=64)
    user_agent = models.CharField("浏览器信息", max_length=512, blank=True, default="")
    device = models.CharField("设备摘要", max_length=128, blank=True, default="")
    last_seen_at = models.DateTimeField("最近活动时间")
    expires_at = models.DateTimeField("过期时间")
    ended_at = models.DateTimeField("结束时间", null=True, blank=True)
    end_reason = models.CharField("结束原因", max_length=32, null=True, blank=True)

    class Meta:
        db_table = "auth_session"
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["code_id", "status", "expires_at"], name="idx_session_code"),
            models.Index(fields=["expires_at"], name="idx_session_expires"),
        ]

    def __str__(self):
        return f"session {self.pk} of code {self.code_id} ({self.status})"

    @property
    def is_online(self) -> bool:
        from common.utils.time import now

        return self.status == STATUS_ACTIVE and self.expires_at > now()
