"""脱敏：请求参数写入操作日志前去掉敏感字段；授权码掩码。"""
from __future__ import annotations

import json
import re

PARAMS_MAX = 4096

# 名称包含这些片段的字段一律丢弃：密码、密钥、令牌
SENSITIVE_PATTERN = re.compile(r"password|passwd|secret|token|credential", re.IGNORECASE)
# 文件上传不记录内容
FILE_MARKER = "<file>"


def mask_params(data, drop_fields=(), max_length: int = PARAMS_MAX) -> str | None:
    """脱敏后的请求参数（JSON 字符串，截断到 4KB）。

    - 名称包含 password / secret / token 的字段被丢弃；
    - drop_fields 指定的字段也被丢弃（例如授权码接口里的明文字段 code）；
    - 其余原样保留。
    """
    if data is None:
        return None
    dropped = {str(f).lower() for f in drop_fields}

    def clean(node, key: str | None = None):
        if key is not None:
            lowered = key.lower()
            if lowered in dropped or SENSITIVE_PATTERN.search(lowered):
                return "***"
        if isinstance(node, dict):
            return {str(k): clean(v, str(k)) for k, v in node.items()}
        if isinstance(node, (list, tuple)):
            return [clean(item) for item in node]
        if hasattr(node, "read"):                     # 上传的文件
            return FILE_MARKER
        if isinstance(node, (str, int, float, bool)) or node is None:
            return node
        return str(node)

    try:
        text = json.dumps(clean(data), ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        text = json.dumps(str(data), ensure_ascii=False)
    if len(text) > max_length:
        text = text[:max_length] + "…"
    return text


def mask_code(code: str, kind: str) -> str:
    """授权码掩码：系统生成取正文第一组 5 位，自定义取前 4 位；不足以还原完整授权码。"""
    value = (code or "").strip()
    if kind == "custom":
        return (value[:4] or "?")[:8]
    return (value[-20:-15] if len(value) >= 20 else value[:5] or "?")[:8]


def mask_input_prefix(raw: str) -> str:
    """验证的授权码不存在时只保留规范化后输入的前 5 位作为掩码，完整输入不落库。"""
    return (raw or "")[:5].ljust(1, "?")[:8] if raw else "?"


def mask_ip(ip: str) -> str:
    """日志展示用的 IP：保留前两段。"""
    parts = (ip or "").split(".")
    if len(parts) == 4:
        return ".".join(parts[:2]) + ".*.*"
    return (ip or "")[:8] + "…"
