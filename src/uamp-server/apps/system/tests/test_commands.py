"""管理命令的测试：init_data 的编排与幂等、seed 的容错、分区清单/预建（SQL 只断言字符串，不执行）。

init_data 依赖的两个种子服务属于别的模块：编排用替身验证；ensure_defaults 是本模块的实现，直接跑。
"""
from __future__ import annotations

import contextlib
import io
import sys
import types
from datetime import date, datetime

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import DatabaseError

from apps.system.management.commands import init_data as init_cmd
from apps.system.management.commands import partition_maintain as maintain_cmd
from apps.system.services import ensure_defaults, get_config
from apps.system.services.definitions import PARAMS
from apps.system.services.partitions import (
    DEFAULT_MONTHS,
    TAIL,
    Month,
    _reorganize_sql,
    ensure_partitions,
    list_partitions,
    month_ranges,
    wanted_months,
)

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 11, 27, 3, 0, 0)


# ------------------------------------------------------------------ init_data：编排
def test_init_data_calls_the_seed_services_then_the_defaults(monkeypatch):
    calls: list[str] = []
    seeded = {
        "apps.admin_user.services": ["SUPER_ADMIN", "ADMIN"],
        "apps.app_group.services": ["数据管理系统"],
    }

    def fake_seed(module_name: str) -> list[str]:
        calls.append(module_name)
        return seeded[module_name]

    monkeypatch.setattr(init_cmd, "seed", fake_seed)
    monkeypatch.setattr(init_cmd, "ensure_defaults", lambda: ["platform.name"])
    out = io.StringIO()
    call_command("init_data", stdout=out)
    text = out.getvalue()
    assert calls == ["apps.admin_user.services", "apps.app_group.services"]    # 先角色、再分组、最后参数
    assert "内置角色：新建 2 项（SUPER_ADMIN、ADMIN）" in text
    assert "预置分组：新建 1 项（数据管理系统）" in text
    assert "系统参数：新建 1 项（platform.name）" in text
    assert "createsuperuser" in text


def test_init_data_is_idempotent(monkeypatch):
    monkeypatch.setattr(init_cmd, "seed", lambda module_name: [])
    monkeypatch.setattr(init_cmd, "ensure_defaults", list)
    out = io.StringIO()
    call_command("init_data", stdout=out)
    assert "内置角色：新建 0 项（已齐全）" in out.getvalue()
    assert "系统参数：新建 0 项（已齐全）" in out.getvalue()


def test_seed_normalizes_the_returned_names(monkeypatch):
    stub = types.ModuleType("uamp_stub_seeder")
    stub.init_data = lambda: [1, "ADMIN"]                                       # 种子服务返回编码列表
    monkeypatch.setitem(sys.modules, "uamp_stub_seeder", stub)
    assert init_cmd.seed("uamp_stub_seeder") == ["1", "ADMIN"]


def test_seed_fails_loudly_when_the_service_is_missing():
    with pytest.raises(CommandError) as caught:
        init_cmd.seed("apps.system.services")                                   # 这个模块存在、但没有 init_data
    assert "没有 init_data" in str(caught.value)
    with pytest.raises(CommandError) as missing:
        init_cmd.seed("apps.no_such_module.services")
    assert "无法加载" in str(missing.value)


# ------------------------------------------------------------------ ensure_defaults：幂等（本模块实现，直接跑）
def test_ensure_defaults_is_idempotent(db):
    first = ensure_defaults()
    assert len(first) == len(PARAMS) and set(first) == {param.key for param in PARAMS}
    assert ensure_defaults() == []
    assert get_config("health.check_interval_seconds") == 60
    assert get_config("system.version") == "V1.1"


# ------------------------------------------------------------------ 分区：清单与预建（只断言 SQL，不执行）
class PartitionCursor:
    """information_schema 的替身：SELECT 按顺序返回预置的行；语句只记录、不执行。"""

    def __init__(self, result_sets=()):
        self._result_sets = list(result_sets)
        self.executed: list[tuple[str, tuple]] = []

    def execute(self, sql, params=None):
        self.executed.append((" ".join(str(sql).split()), tuple(params) if params is not None else ()))

    def fetchall(self):
        return self._result_sets.pop(0) if self._result_sets else []

    def fetchone(self):
        return None


class PartitionConn:
    settings_dict = {"NAME": "uamp"}

    def __init__(self, cursor):
        self._cursor = cursor

    @contextlib.contextmanager
    def cursor(self):
        yield self._cursor


def rows(*names):
    return [(name, description, count) for name, description, count in names]


def test_list_partitions_parses_the_information_schema():
    cursor = PartitionCursor([rows(
        ("p202611", "'2026-12-01'", 15),
        ("p202612", "'2027-01-01'", None),
        ("pmax", "MAXVALUE", 3),
        (None, None, 0),                                                        # 未分区的表：跳过
    )])
    parts = list_partitions(PartitionConn(cursor))
    assert parts == [
        {"name": "p202611", "upper_bound": date(2026, 12, 1), "tail": False, "rows": 15},
        {"name": "p202612", "upper_bound": date(2027, 1, 1), "tail": False, "rows": 0},
        {"name": "pmax", "upper_bound": None, "tail": True, "rows": 3},
    ]
    sql, params = cursor.executed[0]
    assert "information_schema.PARTITIONS" in sql and params == ("uamp", "access_log")


def test_wanted_months_covers_the_current_month_and_backfills_gaps():
    assert [m.name for m in wanted_months(NOW, 4, [])] == ["p202611", "p202612", "p202701", "p202702"]
    existing = [{"upper_bound": date(2026, 10, 1), "tail": False}]              # 只建到 9 月：从断档处补起
    assert [m.name for m in wanted_months(NOW, 4, existing)] == [
        "p202609", "p202610", "p202611", "p202612", "p202701", "p202702",
    ]
    ahead = [{"upper_bound": date(2027, 6, 1), "tail": False}]
    # 之前建得很远的分区保留不动：预建范围始终是"当前月起 months 个月"（只有断档才往前补）
    assert [m.name for m in wanted_months(NOW, 4, ahead)] == ["p202611", "p202612", "p202701", "p202702"]
    assert wanted_months(NOW, 0, []) == [Month(date(2026, 11, 1))]              # months 至少为 1


def test_month_names_and_bounds():
    month = Month(date(2026, 12, 1))
    assert (month.name, month.upper) == ("p202612", "2027-01-01")
    assert [(lo, hi) for lo, hi in month_ranges(datetime(2026, 11, 20), datetime(2027, 1, 5))] == [
        (datetime(2026, 11, 20), datetime(2026, 12, 1)),
        (datetime(2026, 12, 1), datetime(2027, 1, 1)),
        (datetime(2027, 1, 1), datetime(2027, 1, 5)),
    ]


def test_reorganize_keeps_the_tail_partition_last():
    sql = _reorganize_sql([Month(date(2026, 12, 1)), Month(date(2027, 1, 1))])
    assert sql == (
        "ALTER TABLE access_log REORGANIZE PARTITION pmax INTO (\n"
        "  PARTITION p202612 VALUES LESS THAN ('2027-01-01'),\n"
        "  PARTITION p202701 VALUES LESS THAN ('2027-02-01'),\n"
        "  PARTITION pmax VALUES LESS THAN (MAXVALUE)\n)"
    )


def test_ensure_partitions_creates_only_the_missing_months():
    cursor = PartitionCursor([rows(("p202611", "'2026-12-01'", 0), ("pmax", "MAXVALUE", 0))])
    result = ensure_partitions(PartitionConn(cursor), months=4, now=NOW)
    assert result == {"added": ["p202612", "p202701", "p202702"], "partitions": [
        "p202611", "p202612", "p202701", "p202702", "pmax",
    ], "skipped": ""}
    assert len(cursor.executed) == 2                                            # 一次读清单 + 一条 ALTER
    alter = cursor.executed[1][0]
    assert alter.startswith("ALTER TABLE access_log REORGANIZE PARTITION pmax INTO (")
    assert "PARTITION p202611 " not in alter                                    # 已存在的分区不会重建
    assert "PARTITION pmax VALUES LESS THAN (MAXVALUE)" in alter                # 兜底分区始终保留在最后
    assert alter.rindex("PARTITION pmax") > alter.rindex("PARTITION p202702")   # 且排在新建分区之后


def test_ensure_partitions_is_a_noop_when_everything_exists():
    existing = rows(
        ("p202611", "'2026-12-01'", 0), ("p202612", "'2027-01-01'", 0), ("p202701", "'2027-02-01'", 0),
        ("p202702", "'2027-03-01'", 0), ("pmax", "MAXVALUE", 0),
    )
    cursor = PartitionCursor([existing])
    result = ensure_partitions(PartitionConn(cursor), months=4, now=NOW)
    assert result == {"added": [], "partitions": ["p202611", "p202612", "p202701", "p202702", "pmax"], "skipped": ""}
    assert len(cursor.executed) == 1                                            # 没有缺的月份：不执行 ALTER


def test_ensure_partitions_requires_the_tail_partition():
    cursor = PartitionCursor([rows(("p202611", "'2026-12-01'", 0))])            # 迁移 0002 还没执行
    with pytest.raises(RuntimeError) as caught:
        ensure_partitions(PartitionConn(cursor), now=NOW)
    assert TAIL in str(caught.value)


class BusyPartitionCursor(PartitionCursor):
    """另一个 partition_maintain 抢先建好了同名分区：MySQL 1517 / Duplicate partition name。"""

    def execute(self, sql, params=None):
        if str(sql).lstrip().upper().startswith("ALTER"):
            raise DatabaseError(1517, "Duplicate partition name 'p202612'")
        super().execute(sql, params)


def test_ensure_partitions_treats_a_concurrent_run_as_benign():
    cursor = BusyPartitionCursor([
        rows(("p202611", "'2026-12-01'", 0), ("pmax", "MAXVALUE", 0)),
        rows(("p202611", "'2026-12-01'", 0), ("p202612", "'2027-01-01'", 0), ("pmax", "MAXVALUE", 0)),
    ])
    result = ensure_partitions(PartitionConn(cursor), months=4, now=NOW)
    assert result["added"] == [] and result["skipped"]                          # 不算失败
    assert result["partitions"] == ["p202611", "p202612", "pmax"]


def test_ensure_partitions_raises_on_real_errors():
    class DeniedPartitionCursor(PartitionCursor):
        def execute(self, sql, params=None):
            if str(sql).lstrip().upper().startswith("ALTER"):
                raise DatabaseError(1044, "Access denied for user")
            super().execute(sql, params)

    cursor = DeniedPartitionCursor([rows(("p202611", "'2026-12-01'", 0), ("pmax", "MAXVALUE", 0))])
    with pytest.raises(DatabaseError):
        ensure_partitions(PartitionConn(cursor), now=NOW)


# ------------------------------------------------------------------ partition_maintain 命令
def fake_ensure(monkeypatch, result) -> dict:
    captured: dict = {}

    def stub(connection, months=DEFAULT_MONTHS):
        captured["months"] = months
        return result

    monkeypatch.setattr(maintain_cmd, "ensure_partitions", stub)
    return captured


def test_partition_maintain_reports_added_partitions(monkeypatch):
    captured = fake_ensure(monkeypatch, {"added": ["p202612"], "partitions": ["p202611", "p202612", "pmax"],
                                         "skipped": ""})
    out = io.StringIO()
    call_command("partition_maintain", "--months", "6", stdout=out)
    assert captured["months"] == 6
    assert "已预建访问日志分区：p202612" in out.getvalue()
    assert "当前分区：p202611，p202612，pmax" in out.getvalue()


def test_partition_maintain_reports_no_change(monkeypatch):
    result = {"added": [], "partitions": ["p202611", "pmax"], "skipped": ""}
    out = io.StringIO()
    monkeypatch.setattr(maintain_cmd, "ensure_partitions", lambda connection, months=DEFAULT_MONTHS: result)
    call_command("partition_maintain", stdout=out)
    assert "访问日志分区已齐全，无需变更" in out.getvalue()
    assert "当前分区：p202611，pmax" in out.getvalue()


def test_partition_maintain_reports_a_benign_skip(monkeypatch):
    result = {"added": [], "partitions": ["pmax"], "skipped": "1517: Duplicate partition name 'p202612'"}
    monkeypatch.setattr(maintain_cmd, "ensure_partitions", lambda connection, months=DEFAULT_MONTHS: result)
    out = io.StringIO()
    call_command("partition_maintain", stdout=out)
    assert "分区未变更" in out.getvalue()


def test_partition_maintain_turns_failures_into_command_errors(monkeypatch):
    def boom(connection, months=DEFAULT_MONTHS):
        raise RuntimeError("access_log 没有兜底分区 pmax")

    monkeypatch.setattr(maintain_cmd, "ensure_partitions", boom)
    with pytest.raises(CommandError) as caught:
        call_command("partition_maintain", stdout=io.StringIO())
    assert "pmax" in str(caught.value)


def test_partition_maintain_defaults_to_four_months(monkeypatch):
    captured = fake_ensure(monkeypatch, {"added": [], "partitions": [], "skipped": ""})
    call_command("partition_maintain", stdout=io.StringIO())
    assert captured["months"] == DEFAULT_MONTHS
