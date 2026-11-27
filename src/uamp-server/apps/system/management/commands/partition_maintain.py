"""预建访问日志的月份分区（当前月与未来 3 个月）。

首次部署与恢复备份之后各执行一次，平时由每月任务 system.maintain_partitions 自动执行：
    python manage.py partition_maintain
用运行账号执行（它有 ALTER 权限）。并发执行或分区已存在时安静退出，不算失败。
"""
from __future__ import annotations

from django.core.management.base import BaseCommand, CommandError
from django.db import DatabaseError, connection

from apps.system.services.partitions import DEFAULT_MONTHS, ensure_partitions


class Command(BaseCommand):
    help = "预建访问日志的月份分区（当前月与未来 3 个月），可重复执行；需要运行账号的 ALTER 权限"

    def add_arguments(self, parser):
        parser.add_argument("--months", type=int, default=DEFAULT_MONTHS, help="共预建多少个月（含当前月），默认 4")

    def handle(self, *args, **options):
        try:
            result = ensure_partitions(connection, months=options["months"])
        except DatabaseError as exc:
            raise CommandError(f"分区维护失败：{' '.join(str(exc).split())[:300]}") from exc
        except RuntimeError as exc:
            raise CommandError(str(exc)) from exc
        if result["added"]:
            self.stdout.write(self.style.SUCCESS(f"已预建访问日志分区：{'，'.join(result['added'])}"))
        elif result["skipped"]:
            self.stdout.write(self.style.WARNING(f"分区未变更（{result['skipped']}）"))
        else:
            self.stdout.write(self.style.SUCCESS("访问日志分区已齐全，无需变更"))
        self.stdout.write(f"当前分区：{'，'.join(result['partitions'])}")
