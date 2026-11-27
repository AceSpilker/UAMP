"""授权码、会话、使用记录的入参校验与出参序列化。

入参：字段级校验在这里完成（格式、范围、相互约束），业务规则（开关、唯一、状态）交给服务层。
出参：掩码只输出前几位加星号，授权码明文与摘要都不出现在任何输出序列化器里。
"""
from __future__ import annotations

import datetime

from rest_framework import serializers

from .models import AuthCode, AuthCodeUsage
from .services.authz import effective_status
from .services.code import format_hint, normalize, valid_prefix
from .services.manage import MAX_BATCH, default_duration, max_duration

INT_MAX = 2147483647                   # 数据库 int 列的上限
SESSION_STATUSES = ("active", "ended", "revoked", "expired")
DURATION_FIELD = "session_duration_minutes"


def _check_duration(value: int | None) -> int:
    """会话时长（分钟）：1 到系统参数 session.max_duration_minutes；不填取默认值。不合法时抛出字段级错误。"""
    maximum = max_duration()
    if value is None:
        return min(default_duration(), maximum)
    if value > maximum:
        raise serializers.ValidationError(f"会话时长须在 1 到 {maximum} 分钟之间")
    return value


def _check_validity(attrs: dict) -> None:
    """结束时间必须晚于生效时间（两者都填了才比较）。"""
    start_at, expire_at = attrs.get("start_at"), attrs.get("expire_at")
    if start_at is not None and expire_at is not None and expire_at <= start_at:
        raise serializers.ValidationError({"expire_at": ["结束时间必须晚于生效时间"]})


# ------------------------------------------------------------------ 入参
class AuthCodeInputSerializer(serializers.Serializer):
    """生成 / 自定义授权码：AuthCodeInput。"""

    kind = serializers.ChoiceField(choices=("generated", "custom"), default="generated")
    name = serializers.CharField(max_length=128)
    remark = serializers.CharField(max_length=512, allow_blank=True, required=False)
    prefix = serializers.CharField(required=False, allow_blank=True, max_length=32)
    code = serializers.CharField(required=False, allow_blank=True, max_length=64, trim_whitespace=False)
    count = serializers.IntegerField(min_value=1, max_value=MAX_BATCH, default=1)
    start_at = serializers.DateTimeField(required=False, allow_null=True)
    expire_at = serializers.DateTimeField(required=False, allow_null=True)
    max_usage = serializers.IntegerField(min_value=0, max_value=INT_MAX, default=0)
    max_concurrent_sessions = serializers.IntegerField(min_value=0, max_value=INT_MAX, default=0)
    session_duration_minutes = serializers.IntegerField(min_value=1, required=False, allow_null=True)
    app_ids = serializers.ListField(child=serializers.IntegerField(min_value=1), required=False, default=list)
    enable_now = serializers.BooleanField(default=False)

    def validate(self, attrs: dict) -> dict:
        kind = attrs.get("kind") or "generated"
        if kind == "custom":
            if attrs.get("count", 1) != 1:
                raise serializers.ValidationError({"count": ["自定义授权码一次只能录入一个，不参与批量"]})
            if not (attrs.get("code") or "").strip():
                raise serializers.ValidationError({"code": ["请输入自定义授权码"]})
            attrs["prefix"] = None                  # 自定义授权码没有前缀
        else:
            prefix = normalize(attrs.get("prefix") or "")
            if prefix and not valid_prefix(prefix):
                raise serializers.ValidationError({"prefix": ["前缀须为 1 到 8 位大写字母或数字"]})
            attrs["prefix"] = prefix or None        # 留空取系统参数 authcode.prefix
            attrs.pop("code", None)
        _check_validity(attrs)
        try:
            attrs[DURATION_FIELD] = _check_duration(attrs.get(DURATION_FIELD))
        except serializers.ValidationError as exc:
            raise serializers.ValidationError({DURATION_FIELD: exc.detail}) from None
        return attrs


class AuthCodeUpdateSerializer(serializers.Serializer):
    """编辑授权码：名称、备注、有效期、使用次数上限、并发上限、会话时长（整体替换，未出现的可选项置空）。

    使用次数上限、并发上限、会话时长必须填写：漏填会让"不限"悄悄生效，所以按字段错误处理而不是取默认值。
    """

    name = serializers.CharField(max_length=128)
    remark = serializers.CharField(max_length=512, allow_blank=True, required=False, default="")
    start_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    expire_at = serializers.DateTimeField(required=False, allow_null=True, default=None)
    max_usage = serializers.IntegerField(min_value=0, max_value=INT_MAX)
    max_concurrent_sessions = serializers.IntegerField(min_value=0, max_value=INT_MAX)
    session_duration_minutes = serializers.IntegerField(min_value=1)

    def validate_max_usage(self, value: int) -> int:
        code = self.context.get("code")
        if code is not None and value < code.usage_count:
            message = f"不能调低到已用次数（{code.usage_count}）以下；需要立即阻断时请使用禁用"
            raise serializers.ValidationError([message])
        return value

    def validate_session_duration_minutes(self, value: int) -> int:
        return _check_duration(value)

    def validate(self, attrs: dict) -> dict:
        _check_validity(attrs)
        return attrs


class AuthCodeExtendSerializer(serializers.Serializer):
    """延期 / 提前失效：{expire_at}，null = 永久有效，早于当前时间即提前失效。"""

    expire_at = serializers.DateTimeField(allow_null=True)


class AuthCodeReissueSerializer(serializers.Serializer):
    """重新签发：{kind: "generated"} 或 {kind: "custom", code}。"""

    kind = serializers.ChoiceField(choices=("generated", "custom"))
    code = serializers.CharField(required=False, allow_blank=True, max_length=64, trim_whitespace=False)

    def validate(self, attrs: dict) -> dict:
        if attrs["kind"] == "custom" and not (attrs.get("code") or "").strip():
            raise serializers.ValidationError({"code": ["请输入新的自定义授权码"]})
        return attrs


class AuthCodeBatchReissueSerializer(serializers.Serializer):
    """批量重新签发（结果弹窗里的"重新生成"）：{ids: [...], kind: "generated"}，只限系统生成的授权码。"""

    ids = serializers.ListField(child=serializers.IntegerField(min_value=1), min_length=1, max_length=MAX_BATCH)
    kind = serializers.ChoiceField(choices=("generated",), default="generated")


class AuthCodeRevokeSessionsSerializer(serializers.Serializer):
    """强制下线：{session_id}，不传表示下线该授权码的全部在线会话。"""

    session_id = serializers.IntegerField(min_value=1, required=False, allow_null=True)


class AuthCodeAssignSerializer(serializers.Serializer):
    """授权分配（整体替换）：{app_ids}，空数组表示取消全部授权。"""

    app_ids = serializers.ListField(child=serializers.IntegerField(min_value=1))


class SessionListQuerySerializer(serializers.Serializer):
    """会话列表的筛选：status 默认 active，all 表示全部。"""

    status = serializers.ChoiceField(choices=(*SESSION_STATUSES, "all"), default="active", required=False)


# ------------------------------------------------------------------ 出参
class AuthCodeSerializer(serializers.Serializer):
    """授权码（只有掩码，没有明文）。

    status 为实时计算；online_sessions / app_count / apps 由视图按当前页一次算好放进 context。
    """

    id = serializers.IntegerField()
    name = serializers.CharField()
    remark = serializers.CharField(allow_null=True)
    kind = serializers.CharField()
    code_hint = serializers.SerializerMethodField()
    prefix = serializers.CharField(allow_null=True)
    status = serializers.SerializerMethodField()
    start_at = serializers.DateTimeField(allow_null=True)
    expire_at = serializers.DateTimeField(allow_null=True)
    max_usage = serializers.IntegerField()
    usage_count = serializers.IntegerField()
    max_concurrent_sessions = serializers.IntegerField()
    session_duration_minutes = serializers.IntegerField()
    online_sessions = serializers.SerializerMethodField()
    app_count = serializers.SerializerMethodField()
    apps = serializers.SerializerMethodField()
    created_by = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    updated_at = serializers.DateTimeField()

    def get_code_hint(self, obj: AuthCode) -> str:
        return format_hint(obj.code_hint, obj.kind)

    def get_status(self, obj: AuthCode) -> str:
        status = self.context.get("statuses", {}).get(obj.pk)
        return status if status else effective_status(obj)

    def _stats(self, obj: AuthCode) -> dict:
        stats = self.context.get("stats", {}).get(obj.pk)
        if stats is None:
            from .services.manage import code_stats

            stats = code_stats([obj.pk])[obj.pk]
        return stats

    def get_online_sessions(self, obj: AuthCode) -> int:
        return self._stats(obj)["online_sessions"]

    def get_app_count(self, obj: AuthCode) -> int:
        return self._stats(obj)["app_count"]

    def get_apps(self, obj: AuthCode) -> list[dict]:
        return self._stats(obj)["apps"]


class SessionInfoSerializer(serializers.Serializer):
    """授权码的会话列表项：SessionInfo。"""

    id = serializers.IntegerField()
    status = serializers.CharField()
    ip = serializers.CharField()
    device = serializers.CharField()
    user_agent = serializers.CharField()
    duration_minutes = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    last_seen_at = serializers.DateTimeField()
    expires_at = serializers.DateTimeField()
    ended_at = serializers.DateTimeField(allow_null=True)
    end_reason = serializers.CharField(allow_null=True)


class AuthUsageSerializer(serializers.Serializer):
    """授权使用记录：AuthUsage。code_name 取自关联的授权码（已删除的也能取到），会话起止时间取自会话记录。"""

    id = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    code_id = serializers.IntegerField(allow_null=True)
    code_name = serializers.SerializerMethodField()
    code_hint = serializers.SerializerMethodField()
    result = serializers.CharField()
    reason = serializers.SerializerMethodField()
    ip = serializers.CharField()
    user_agent = serializers.CharField()
    device = serializers.CharField()
    session_id = serializers.IntegerField(allow_null=True)
    session_started_at = serializers.SerializerMethodField()
    session_ended_at = serializers.SerializerMethodField()

    def _session(self, obj: AuthCodeUsage):
        """使用记录关联的会话记录（视图按当前页一次取好放进 context）。"""
        return self.context.get("sessions", {}).get(obj.session_id)

    def get_code_name(self, obj: AuthCodeUsage) -> str | None:
        return obj.code.name if obj.code_id and obj.code else None

    def get_code_hint(self, obj: AuthCodeUsage) -> str:
        return format_hint(obj.code_hint, obj.code.kind if obj.code_id and obj.code else "generated")

    def get_reason(self, obj: AuthCodeUsage) -> int | None:
        return int(obj.reason) if obj.reason else None

    def get_session_started_at(self, obj: AuthCodeUsage) -> datetime.datetime | None:
        session = self._session(obj)
        return session.created_at if session else None

    def get_session_ended_at(self, obj: AuthCodeUsage) -> datetime.datetime | None:
        session = self._session(obj)
        return session.ended_at if session else None
