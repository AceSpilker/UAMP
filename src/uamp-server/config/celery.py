"""Celery 应用。导入阶段不连接数据库与 Redis：连接发生在首个任务被投递或执行时。"""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.prod")

app = Celery("uamp")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()
