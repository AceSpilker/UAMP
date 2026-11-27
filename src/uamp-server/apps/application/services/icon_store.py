"""图标内容的校验与转存：类型识别、位图转 PNG 并缩到 64px 以内、SVG 检查、SHA-256。

图标以 data URL 的形式存进数据库，不落盘。内容不信任文件扩展名与 Content-Type，一律按实际字节识别：
位图经 Pillow 重新解码、重新编码后保存，原文件里夹带的内容不会进数据库；SVG 原样保存，只允许用在 <img> 的 src 里。
"""
from __future__ import annotations

import base64
import hashlib
import io
import re
import warnings

from PIL import Image, ImageOps

from common.exceptions.errors import param_error

MAX_BYTES = 256 * 1024
MAX_SIDE = 64
# 像素总数上限：几十 KB 的压缩图也能解出上亿像素，先看尺寸再解码
MAX_PIXELS = 4096 * 4096
MIME = {"png": "image/png", "jpeg": "image/jpeg", "gif": "image/gif", "webp": "image/webp", "ico": "image/x-icon",
        "svg": "image/svg+xml"}
PROBE_TYPES = ("png", "jpeg", "gif", "webp", "ico", "svg")       # 探测时接受的类型
UPLOAD_TYPES = ("png", "jpeg", "svg")                             # 上传时接受的类型
# SVG 里的危险内容：<img> 上下文里脚本本来不会执行，这里再挡一层，防止图标被用到别处。
# SVG 自带的动画元素（animate 等）是无害的，不在其列。
_SVG_FORBIDDEN = re.compile(
    r"<\s*(script|foreignobject|iframe|embed|object|meta|link|base|applet|handler|audio|video)\b"
    r"|javascript\s*:|\bon[a-z]+\s*=|<!entity|<!doctype|\bdata\s*:\s*text/html",
    re.IGNORECASE,
)


class IconInvalid(Exception):
    """图标类型或内容不合法。"""


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def to_data_url(mime: str, content: bytes) -> str:
    return f"data:{mime};base64," + base64.b64encode(content).decode("ascii")


def _is_svg(data: bytes) -> bool:
    """根元素必须是 <svg>（允许前面有 XML 声明与注释）；HTML 页面里内嵌的 <svg> 不算。"""
    text = data.decode("utf-8-sig", errors="replace").lstrip(" \t\r\n")
    if not text.startswith("<"):
        return False
    while text.startswith("<?"):
        end = text.find("?>")
        if end < 0:
            return False
        text = text[end + 2:].lstrip()
    while text.startswith("<!--"):
        end = text.find("-->")
        if end < 0:
            return False
        text = text[end + 3:].lstrip()
    return re.match(r"<svg[\s>/]", text, re.IGNORECASE) is not None


def detect_kind(data: bytes) -> str | None:
    """按文件头识别类型：png / jpeg / gif / webp / ico / svg；认不出返回 None。"""
    data = data or b""
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return "png"
    if data[:3] == b"\xff\xd8\xff":
        return "jpeg"
    if data[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    if data[:4] == b"\x00\x00\x01\x00" and len(data) >= 6:
        return "ico"
    if _is_svg(data):
        return "svg"
    return None


def bitmap_to_png(data: bytes) -> bytes:
    """位图重新解码后转成 PNG，最长边缩到 MAX_SIDE 以内（小图不放大）。动图取第一帧。"""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(io.BytesIO(data)) as source:
                if source.width * source.height > MAX_PIXELS:
                    raise IconInvalid("图片尺寸过大")
                source.load()                                  # 真正解码：文件损坏在这里报错
                if getattr(source, "n_frames", 1) > 1:
                    source.seek(0)
                try:
                    image = ImageOps.exif_transpose(source)
                except Exception:
                    image = source
                transparent = image.mode in ("RGBA", "LA", "PA", "P", "LA;I")
                image = image.convert("RGBA" if transparent else "RGB")
                image.thumbnail((MAX_SIDE, MAX_SIDE), Image.Resampling.LANCZOS)
                output = io.BytesIO()
                image.save(output, "PNG", optimize=True)
                return output.getvalue()
    except IconInvalid:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning, OSError, ValueError, SyntaxError) as exc:
        raise IconInvalid("图片无法解码") from exc


def validate_svg(data: bytes) -> bytes:
    """SVG 原样保存，但先确认是 UTF-8 文本且不含脚本、事件、外链样式表等内容。"""
    try:
        data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise IconInvalid("SVG 不是 UTF-8 文本") from exc
    if _SVG_FORBIDDEN.search(data.decode("utf-8-sig", errors="replace")):
        raise IconInvalid("SVG 含不允许的内容（脚本、事件处理、外部样式表等）")
    return data


def transcode(data: bytes, *, allowed=PROBE_TYPES) -> tuple[str, bytes]:
    """校验并转存：返回 (MIME, 入库的字节)。超过 256 KB、类型不支持、解码失败都抛 IconInvalid。"""
    if not data:
        raise IconInvalid("内容为空")
    if len(data) > MAX_BYTES:
        raise IconInvalid("超过大小限制（256KB）")
    kind = detect_kind(data)
    if kind is None:
        raise IconInvalid("不是支持的图片类型")
    if kind not in allowed:
        raise IconInvalid(f"不支持的图标类型：{kind}")
    if kind == "svg":
        return MIME["svg"], validate_svg(data)
    return MIME["png"], bitmap_to_png(data)


def build_upload(uploaded) -> tuple[str, str]:
    """管理员上传的图标 → (data URL, SHA-256)。不合法抛 BizError(10001)，字段名 file。"""
    data = uploaded.read()
    if len(data) > MAX_BYTES:
        raise param_error("file", "图标不能超过 256 KB")
    kind = detect_kind(data)
    if kind not in UPLOAD_TYPES:
        raise param_error("file", "只支持 PNG / JPEG / SVG 格式的图标")
    try:
        mime, content = transcode(data, allowed=UPLOAD_TYPES)
    except IconInvalid as exc:
        raise param_error("file", f"图标内容不合法：{exc}") from None
    return to_data_url(mime, content), sha256_hex(content)


__all__ = [
    "MAX_BYTES",
    "MAX_SIDE",
    "MIME",
    "PROBE_TYPES",
    "UPLOAD_TYPES",
    "IconInvalid",
    "bitmap_to_png",
    "build_upload",
    "detect_kind",
    "sha256_hex",
    "to_data_url",
    "transcode",
    "validate_svg",
]
