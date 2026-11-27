"""staging 的单元测试：复制整棵配置树、先放入候选片段再改写路径、nginx -t -c 的调用形式、emerg 行、清理。

配置树用的是设计文档里真实的 nginx.conf、00-uamp-http.conf、uamp-platform.conf。
nginx 的调用换成替身：它不执行任何程序，只在被调用的那一刻读出暂存目录里的文件，供断言使用。
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import TYPE_CHECKING, Any

import pytest
from support import FIXTURES, OLD_FRAGMENT, access_log_line, block

from app import errors, settings, staging

if TYPE_CHECKING:  # Layout 只用于类型标注：运行期不再导入一遍 conftest
    from conftest import Layout

# 平台配置里使用的三类固定路径前缀；测试里把它们换成临时路径（相当于自定义了 UAMP_* 配置项）
PLATFORM_PREFIXES = ("/etc/nginx", "/var/log/uamp", "/run/uamp")


def install_platform_tree(root: Path, fragment: Path, error_log: Path, pid: Path) -> None:
    """把平台的配置树复制到临时目录，并把三个前缀换成测试用的路径。"""
    subs = {
        "/etc/nginx": str(root),
        "/var/log/uamp": str(error_log.parent),
        "/run/uamp": str(pid.parent),
    }
    source_root = FIXTURES / "nginx"
    for source in source_root.rglob("*"):
        if not source.is_file():
            continue
        text = source.read_text(encoding="utf-8")
        for old, new in subs.items():
            text = text.replace(old, new)
        target = root / source.relative_to(source_root)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    fragment.parent.mkdir(parents=True, exist_ok=True)
    fragment.write_text(OLD_FRAGMENT, encoding="utf-8")


class Runner:
    """subprocess.run 的替身留下的现场。"""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.kwargs: dict[str, Any] = {}
        self.files: dict[str, str] = {}
        self.dirs: list[str] = []
        self.links: list[str] = []
        self.stage: Path | None = None
        self.returncode = 0
        self.stdout = ""
        self.stderr = ""
        self.timeout = False


@pytest.fixture
def runner(monkeypatch: pytest.MonkeyPatch) -> Runner:
    runner = Runner()

    def fake_run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        runner.calls.append(argv)
        runner.kwargs = kwargs
        conf = Path(argv[-1])
        tree, runner.stage = conf.parent, conf.parent.parent
        entries = sorted(runner.stage.rglob("*"))
        runner.files = {
            str(path.relative_to(runner.stage)): path.read_bytes().decode("utf-8", "replace")
            for path in entries
            if path.is_file() and not path.is_symlink()
        }
        runner.dirs = [str(path.relative_to(runner.stage)) for path in entries if path.is_dir()]
        runner.links = [str(path.relative_to(runner.stage)) for path in entries if path.is_symlink()]
        if runner.timeout:
            raise subprocess.TimeoutExpired(argv, staging.NGINX_TEST_TIMEOUT)
        return subprocess.CompletedProcess(argv, runner.returncode, runner.stdout, runner.stderr.format(tree=tree))

    monkeypatch.setattr(staging.subprocess, "run", fake_run)
    return runner


@pytest.fixture
def platform(layout: Layout, runner: Runner) -> Path:
    install_platform_tree(layout.etc, layout.fragment, layout.error_log, layout.pid)
    return layout.etc


def staging_root(layout: Layout) -> Path:
    return layout.state / "staging"


def test_nginx_t_runs_against_a_staged_copy_of_the_whole_tree(layout: Layout, runner: Runner, platform: Path) -> None:
    fragment = block(access_log=access_log_line(layout.error_log))
    live_before = {path: path.read_bytes() for path in layout.etc.rglob("*") if path.is_file()}
    staging.validate(fragment)

    assert len(runner.calls) == 1 and runner.stage is not None
    assert runner.calls[0] == [str(layout.bin), "-t", "-c", str(runner.stage / "nginx" / "nginx.conf")]
    assert runner.kwargs["timeout"] == 15
    assert not runner.kwargs.get("shell")                             # 参数列表，不经过 shell

    stage, tree = runner.stage, runner.stage / "nginx"
    staged = runner.files
    assert staged.keys() >= {                                         # 整棵树都在，包括证书
        "nginx/nginx.conf",
        "nginx/mime.types",
        "nginx/conf.d/00-uamp-http.conf",
        "nginx/conf.d/uamp-platform.conf",
        "nginx/certs/fullchain.pem",
        "nginx/certs/privkey.pem",
        "nginx/uamp/uamp.conf",
    }
    assert {"logs", "run"} <= set(runner.dirs)

    # 主配置：include、日志、pid 都指向暂存副本
    assert f"include       {tree}/mime.types;" in staged["nginx/nginx.conf"]
    assert f"error_log  {stage}/logs/error.log notice;" in staged["nginx/nginx.conf"]
    assert f"pid        {stage}/run/nginx.pid;" in staged["nginx/nginx.conf"]
    assert f"access_log  {stage}/logs/access.log  main;" in staged["nginx/nginx.conf"]
    assert f"include {tree}/conf.d/*.conf;" in staged["nginx/nginx.conf"]
    # 站点配置：证书与片段的 include 指向暂存副本
    assert f"ssl_certificate      {tree}/certs/fullchain.pem;" in staged["nginx/conf.d/uamp-platform.conf"]
    assert f"ssl_certificate_key  {tree}/certs/privkey.pem;" in staged["nginx/conf.d/uamp-platform.conf"]
    assert f"include {tree}/uamp/uamp.conf;" in staged["nginx/conf.d/uamp-platform.conf"]
    # 与路径无关的内容原样保留
    assert "resolver  127.0.0.11 valid=10s ipv6=off;" in staged["nginx/conf.d/00-uamp-http.conf"]
    assert staged["nginx/mime.types"] == (FIXTURES / "nginx" / "mime.types").read_text(encoding="utf-8")

    # 线上的文件一个都没有被动过；暂存目录用完即删
    assert {path: path.read_bytes() for path in layout.etc.rglob("*") if path.is_file()} == live_before
    assert f"include       {layout.etc}/mime.types;" in (layout.etc / "nginx.conf").read_text(encoding="utf-8")
    assert list(staging_root(layout).iterdir()) == []


def test_candidate_is_written_before_the_paths_are_rewritten(layout: Layout, runner: Runner, platform: Path) -> None:
    # 顺序反过来的话，候选片段里的 access_log 仍指向线上的日志目录
    fragment = block(access_log=access_log_line(layout.error_log))
    staging.validate(fragment)

    staged = runner.files["nginx/uamp/uamp.conf"]
    assert f"access_log {runner.stage}/logs/uamp-access.json uamp_json;" in staged
    assert str(layout.error_log.parent) not in staged
    assert 'set $uamp_target "10.0.0.11:8081";' in staged               # 指令本身不变
    assert OLD_FRAGMENT not in staged                                   # 旧片段已被候选内容替换


def test_failed_test_reports_emerg_lines_with_live_paths(layout: Layout, runner: Runner, platform: Path) -> None:
    runner.returncode = 1
    runner.stderr = (
        'nginx: [emerg] unknown directive "foo" in {tree}/uamp/uamp.conf:12\n'
        "nginx: configuration file {tree}/nginx.conf test failed\n"
    )
    with pytest.raises(errors.ValidationError) as info:
        staging.validate(OLD_FRAGMENT)
    assert (info.value.code, info.value.status) == ("VALIDATION_FAILED", 422)
    assert info.value.detail == f'nginx: [emerg] unknown directive "foo" in {layout.etc}/uamp/uamp.conf:12'
    assert list(staging_root(layout).iterdir()) == []                 # 失败同样清理


def test_failed_test_without_emerg_reports_the_whole_output(layout: Layout, runner: Runner, platform: Path) -> None:
    runner.returncode = 1
    runner.stderr = "nginx: [alert] could not open error log file\n\n"
    with pytest.raises(errors.ValidationError) as info:
        staging.validate(OLD_FRAGMENT)
    assert info.value.detail == "nginx: [alert] could not open error log file"


def test_timeout_is_a_validation_failure_and_still_cleans_up(layout: Layout, runner: Runner, platform: Path) -> None:
    runner.timeout = True
    with pytest.raises(errors.ValidationError) as info:
        staging.validate(OLD_FRAGMENT)
    assert "15 秒" in info.value.detail
    assert list(staging_root(layout).iterdir()) == []


def test_symlinks_are_not_followed_when_rewriting(layout: Layout, runner: Runner, platform: Path) -> None:
    # 指向线上片段的软链接：改写时若跟随它，写的就是线上文件
    (layout.etc / "conf.d" / "link.conf").symlink_to(layout.fragment)
    staging.validate(block(access_log=access_log_line(layout.error_log)))
    assert runner.links == ["nginx/conf.d/link.conf"]
    assert layout.fragment.read_text(encoding="utf-8") == OLD_FRAGMENT


def test_candidate_replaces_a_symlinked_fragment_without_writing_through_it(
    layout: Layout, runner: Runner, platform: Path
) -> None:
    real = layout.fragment.parent / "real.conf"
    real.write_text(OLD_FRAGMENT, encoding="utf-8")
    layout.fragment.unlink()
    layout.fragment.symlink_to(real)
    staging.validate(block(access_log=access_log_line(layout.error_log)))
    assert real.read_text(encoding="utf-8") == OLD_FRAGMENT            # 软链接的目标没有被改写
    assert "nginx/uamp/uamp.conf" in runner.files                     # 副本里换成了一个普通文件
    assert "nginx/uamp/uamp.conf" not in runner.links
    assert f"access_log {runner.stage}/logs/uamp-access.json uamp_json;" in runner.files["nginx/uamp/uamp.conf"]


def test_replacements_maps_the_three_prefixes() -> None:
    stage, tree = Path("/STAGE"), Path("/STAGE/nginx")
    assert staging.replacements(stage, tree) == [
        (str(settings.NGINX_ETC), str(tree)),
        (str(settings.ERROR_LOG.parent), str(stage / "logs")),
        (str(settings.PID_FILE.parent), str(stage / "run")),
    ]


def test_rewrite_paths_respects_path_boundaries() -> None:
    subs = [("/var/log/uamp", "/STAGE/logs"), ("/etc/nginx", "/STAGE/nginx")]
    text = (
        "error_log  /var/log/uamp/error.log notice;\n"
        'access_log "/var/log/uamp/access.log" main;\n'
        "error_log /var/log/uamp-old/x.log;\n"
        "error_log /x/var/log/uamp/y.log;\n"
        "include /etc/nginx/conf.d/*.conf;\n"
        "include /x/etc/nginx/y.conf;\n"
    )
    assert staging.rewrite_paths(text, subs) == (
        "error_log  /STAGE/logs/error.log notice;\n"
        'access_log "/STAGE/logs/access.log" main;\n'
        "error_log /var/log/uamp-old/x.log;\n"                        # 只是开头相同的路径不受影响
        "error_log /x/var/log/uamp/y.log;\n"
        "include /STAGE/nginx/conf.d/*.conf;\n"
        "include /x/etc/nginx/y.conf;\n"
    )
    assert staging.rewrite_paths(text, []) == text


def test_rewrite_paths_prefers_the_longest_prefix() -> None:
    subs = [("/a/b", "/S/etc"), ("/a/b/logs", "/S/logs")]
    assert staging.rewrite_paths("x /a/b/logs/e.log; y /a/b/c.conf;", subs) == (
        "x /S/logs/e.log; y /S/etc/c.conf;"
    )


def test_purge_removes_leftover_staging_directories(layout: Layout) -> None:
    root = staging_root(layout)
    (root / "tmpA" / "nginx").mkdir(parents=True)
    (root / "tmpA" / "nginx" / "nginx.conf").write_text("x", encoding="utf-8")
    (root / "tmpB").mkdir()
    (root / "stray").write_text("", encoding="utf-8")
    staging.purge()
    assert list(root.iterdir()) == []
