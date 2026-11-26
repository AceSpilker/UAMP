# UAMP 统一应用管理平台

UAMP（Unified Application Management Platform，统一应用管理平台）V1.1：基于 Python Django 与 Nginx 构建，用一个域名、一套授权码、一份可视化配置，把多个独立部署的前端应用统一接入、统一授权、统一代理、统一管理。

当前仓库内容是 **V1.1 的设计文档中心**。项目代码按文档中的规划逐步加入（后端 `uamp-server/`、前端 `uamp-web/`、Nginx Agent `uamp-nginx-manager/`、部署文件 `deploy/`）。

## 文档

- 入口是 `docs/index.html`，纯静态、零依赖，双击即可打开。
- 本地预览：`python3 serve_docs.py 8931`，然后访问 <http://127.0.0.1:8931/>。
- 目录怎么用、文档怎么写，见文档中心里的「文档中心指南」。

| 分组 | 文档 |
| --- | --- |
| 总体设计 | 项目概览、系统功能架构、系统技术架构、业务流程设计、页面结构与原型（62 张可点击的原型图，PC 与手机各一套，支持中英文切换） |
| 核心设计 | 授权验证与权限控制、应用与授权管理设计、Nginx 代理与动态配置、Nginx Agent 设计、数据库设计与 ER 图、Django 后端工程结构、前端工程结构、RESTful API 接口文档、监控、日志与系统管理 |
| 交付与运维 | 部署方案与部署文档、运维文档、核心业务测试用例、实施计划、文档中心指南 |

## 技术栈

- 后端：Python · Django · Django REST Framework
- 前端：Vue 3 · TypeScript · Element Plus（PC 与平板）· Vant（手机）——门户与管理后台在同一个单页应用里，CSS Grid 布局，vue-i18n 国际化
- Nginx Agent：Python，负责配置校验、备份、发布与回滚
- 数据与任务：MySQL · Redis · Celery
- 部署：Docker Compose（只提供 HTTPS；全平台统一北京时间）
