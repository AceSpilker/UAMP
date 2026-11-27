"""暂存校验：复制整棵配置树 → 放入候选片段 → 改写三类路径前缀 → nginx -t -c。

直接对线上配置执行 nginx -t 并不安全：它会打开日志文件并创建 pid 文件，等于对运行环境产生副作用，
而且校验的是"当前文件"而不是"候选内容"。所以把 /etc/nginx 整棵树复制到状态目录下的一次性暂存目录里做。

前提：主配置与站点配置中所有 include、日志、pid 都使用以三个固定前缀开头的绝对路径（平台提供的
配置已经满足）。部署时如果要自定义这些路径，改对应的 UAMP_* 配置项即可，改写规则跟着配置走。
"""

import contextlib
import logging
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from . import settings
from .errors import ValidationError

logger = logging.getLogger("uamp.agent")

NGINX_TEST_TIMEOUT = 15
TREE_NAME = "nginx"
_REWRITABLE = frozenset({".conf", ".types"})


def replacements(stage: Path, tree: Path) -> list[tuple[str, str]]:
    """副本里要改写的三类固定路径前缀：include、日志、pid 全部落到暂存目录，nginx -t 不碰线上的任何文件。"""
    return [
        (str(settings.NGINX_ETC), str(tree)),                  # include → 暂存副本
        (str(settings.ERROR_LOG.parent), str(stage / "logs")),  # 日志 → 暂存目录
        (str(settings.PID_FILE.parent), str(stage / "run")),    # pid → 暂存目录
    ]


def rewrite_paths(text: str, subs: list[tuple[str, str]]) -> str:
    """把固定前缀改写到暂存目录。

    一次匹配、长的前缀优先，并且要求前缀前后都是路径边界（分隔符、空白、引号或行尾）：
    /var/log/uamp-access.json 这类只是开头相同的路径不受影响。
    """
    if not subs:
        return text
    table = dict(subs)
    prefixes = sorted(table, key=len, reverse=True)
    pattern = "(?<![A-Za-z0-9._-])(?:" + "|".join(re.escape(prefix) for prefix in prefixes) + ")(?![A-Za-z0-9._-])"
    return re.sub(pattern, lambda match: table[match.group(0)], text)


def run_test(conf: Path) -> tuple[int, str]:
    """nginx -t 的唯一调用形式：参数列表写死，路径由 Agent 自己生成，不经过 shell。返回 (退出码, 合并后的输出)。"""
    try:
        proc = subprocess.run(
            [str(settings.NGINX_BIN), "-t", "-c", str(conf)],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=NGINX_TEST_TIMEOUT,
            check=False,
        )
    except subprocess.TimeoutExpired:
        raise ValidationError(f"nginx -t 在 {NGINX_TEST_TIMEOUT} 秒内没有结束") from None
    return proc.returncode, (proc.stdout or "") + (proc.stderr or "")


def validate(fragment: str) -> None:
    """在暂存副本上校验候选片段；不通过抛 ValidationError，detail 是输出中的 emerg 行。成败都会删除暂存目录。"""
    root = settings.STATE_DIR / "staging"
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root) as tmp:      # 退出时自动删除
        stage = Path(tmp)
        tree = stage / TREE_NAME
        (stage / "logs").mkdir()
        (stage / "run").mkdir()
        shutil.copytree(settings.NGINX_ETC, tree, symlinks=True)      # 复制整棵配置树，软链接原样保留
        _place_fragment(tree, fragment)                               # 先放入候选片段：下面的改写要连它一起改
        subs = replacements(stage, tree)
        for path in tree.rglob("*"):
            # 只改写副本里自己的普通文件：不跟随软链接，免得写到它指向的线上文件
            if path.is_symlink() or not path.is_file() or path.suffix not in _REWRITABLE:
                continue
            text = path.read_text(encoding="utf-8", errors="surrogateescape")
            rewritten = rewrite_paths(text, subs)
            if rewritten != text:
                path.write_text(rewritten, encoding="utf-8", errors="surrogateescape")
        code, output = run_test(tree / "nginx.conf")
        if code != 0:
            raise ValidationError(restore_paths(pick_errors(output), subs))


def pick_errors(output: str) -> str:
    """取出输出中的 emerg 行；一行 emerg 都没有时（例如只有 alert / crit）给出全部非空输出。"""
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    emerg = [line for line in lines if "[emerg]" in line]
    return "\n".join(emerg or lines)


def restore_paths(text: str, subs: list[tuple[str, str]]) -> str:
    """把报错信息里的暂存路径换回线上路径，管理员看到的是 /etc/nginx/uamp/uamp.conf:12 这样的位置。"""
    for old, new in subs:
        text = text.replace(new, old)
    return text


def purge() -> None:
    """清掉上次异常退出遗留的暂存目录。Agent 是单实例，启动时暂存目录里不应该有别的东西。"""
    root = settings.STATE_DIR / "staging"
    try:
        entries = list(root.iterdir())
    except OSError:
        return
    for entry in entries:
        if entry.is_dir() and not entry.is_symlink():
            shutil.rmtree(entry, ignore_errors=True)
        else:
            with contextlib.suppress(OSError):
                entry.unlink()


def _place_fragment(tree: Path, fragment: str) -> None:
    target = tree / settings.FRAGMENT_PATH.relative_to(settings.NGINX_ETC)
    if target.is_symlink() or target.exists():
        target.unlink()            # 不跟随软链接：候选片段必须落在副本自己的文件里
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(fragment.encode("utf-8"))
