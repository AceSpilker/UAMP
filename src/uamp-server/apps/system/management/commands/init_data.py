"""初始化数据（幂等）：内置角色、预置分组、系统参数。首个超级管理员用 createsuperuser 创建。

内置角色与预置分组由各自模块的服务写入（apps.admin_user.services.init_data、
apps.app_group.services.init_data），它们返回本次新建的编码；系统参数由 ensure_defaults() 补齐。
已存在的数据不覆盖：管理员改过的角色名称、分组名称与排序都保持不变，所以重复执行是安全的。
"""
from __future__ import annotations

from importlib import import_module

from django.core.management.base import BaseCommand, CommandError

from apps.system.services.config import ensure_defaults

# (显示名, 提供 init_data() 的服务模块)。角色与分组的默认值由各自的模块维护
SEEDERS = (
    ("内置角色", "apps.admin_user.services"),
    ("预置分组", "apps.app_group.services"),
)


def seed(module_name: str) -> list[str]:
    """调用某个模块的 init_data()，返回它新建的编码。模块还没有这个服务时明确报错，不悄悄跳过。"""
    try:
        module = import_module(module_name)
    except ImportError as exc:
        raise CommandError(f"无法加载 {module_name}：{exc}") from exc
    service = getattr(module, "init_data", None)
    if not callable(service):
        raise CommandError(f"{module_name} 里没有 init_data()：请确认该模块的初始化服务已实现")
    return [str(name) for name in (service() or [])]


def _suffix(created: list[str]) -> str:
    return f"（{'、'.join(created)}）" if created else "（已齐全）"


class Command(BaseCommand):
    help = "写入内置角色、预置分组与系统参数（幂等，可重复执行）"

    def handle(self, *args, **options):
        for label, module_name in SEEDERS:
            created = seed(module_name)
            self.stdout.write(self.style.SUCCESS(f"{label}：新建 {len(created)} 项{_suffix(created)}"))
        params = ensure_defaults()
        self.stdout.write(self.style.SUCCESS(f"系统参数：新建 {len(params)} 项{_suffix(params)}"))
        self.stdout.write(self.style.SUCCESS("初始数据已就绪（首个超级管理员请用 createsuperuser 创建）"))
