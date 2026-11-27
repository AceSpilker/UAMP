"""ASGI 入口。平台按同步 WSGI（Gunicorn）部署，保留此文件只为兼容标准工程结构。"""
import os

from django.core.asgi import get_asgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

application = get_asgi_application()
