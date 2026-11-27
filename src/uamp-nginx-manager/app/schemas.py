"""请求与响应模型。

请求体里只有配置内容、版本号与哈希，没有任何路径或命令字段；多出来的字段（path、cmd……）一律拒绝，
而不是悄悄忽略。响应模型的字段与接口契约（Nginx Agent 一节）逐一对应，可空的字段输出 null、不省略键。
"""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class _Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ValidateRequest(_Request):
    content: str


class PublishRequest(_Request):
    version_no: int = Field(ge=1, le=2147483647)
    content: str
    content_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    operator: str = Field(default="uamp-server", max_length=64, pattern=r"^[A-Za-z0-9_.@-]*$")


# 回滚的请求体与发布相同；内容取自请求体，由 Django 从数据库里取出
RollbackRequest = PublishRequest


class EmptyRequest(_Request):
    """重载、重开日志：请求体是 {}（或不带请求体）。"""


class Step(BaseModel):
    step: str
    ok: bool
    ms: int | None = None
    file: str | None = None


class FragmentInfo(BaseModel):
    exists: bool
    size: int | None = None
    hash: str | None = None
    modified_at: str | None = None


class Paths(BaseModel):
    nginx_bin: str
    nginx_etc: str
    fragment_path: str
    pid_file: str
    error_log: str


class StatusData(BaseModel):
    running: bool
    master_pid: int | None
    workers: int | None
    version: str | None
    started_at: str | None
    last_reload_at: str | None
    fragment: FragmentInfo
    paths: Paths
    upstream_allowlist: list[str]
    upstream_domain_allowlist: list[str]
    agent_version: str


class ConfigData(BaseModel):
    content: str | None = None
    hash: str | None = None
    size: int | None = None
    modified_at: str | None = None


class ValidateData(BaseModel):
    valid: bool = True
    output: str = ""


class PublishData(BaseModel):
    version_no: int
    content_hash: str
    rolled_back: bool = False
    steps: list[Step]


class ReloadData(BaseModel):
    reloaded: bool = True
    steps: list[Step]


class ReopenLogsData(BaseModel):
    reopened: bool = True


class HistoryFile(BaseModel):
    name: str
    kind: Literal["replaced", "published"]
    version_no: int | None = None
    hash: str
    size: int
    modified_at: str | None = None


class HistoryData(BaseModel):
    files: list[HistoryFile]


class ErrorLogData(BaseModel):
    lines: list[str]
    truncated: bool
