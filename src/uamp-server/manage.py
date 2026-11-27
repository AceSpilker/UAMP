#!/usr/bin/env python
"""Django 管理入口。

环境切换由 DJANGO_SETTINGS_MODULE 决定，未设置时按本地开发配置启动。
本地开发：与本文件同目录的 .env（由 .env.example 复制而来）会被自动读取，已在环境里设置的变量优先；
容器里不用这个文件，全部由部署编排注入。
"""
import os
import sys

BASE_DIR = os.path.dirname(os.path.abspath(__file__))


def load_env_file() -> None:
    path = os.path.join(BASE_DIR, ".env")
    if os.environ.get("UAMP_SKIP_ENV_FILE") or not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key, value = key.strip(), value.strip().strip('"').strip("'")
            if key and key not in os.environ:
                os.environ[key] = value


def main():
    load_env_file()
    os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError("无法导入 Django，请确认已按 requirements 安装依赖并激活了虚拟环境") from exc
    execute_from_command_line(sys.argv)


if __name__ == "__main__":
    main()
