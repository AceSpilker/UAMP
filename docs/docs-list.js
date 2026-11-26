// ============================================================
// 文档清单：左侧一级菜单按此数组顺序展示
//   file  : docs/ 目录下的 html 文件名（必填）
//   title : 菜单显示名（选填，默认取文件名去掉扩展名）
//   section: 分组标题（选填）——写在该组第一篇文档上，之前的文档归入上一组
// ============================================================
window.DOCS = [
  { section: '一 · 总体设计' },
  { file: 'overview.html',            title: '项目概览' },
  { file: 'function-architecture.html', title: '系统功能架构' },
  { file: 'tech-architecture.html',   title: '系统技术架构' },
  { file: 'business-flow.html',       title: '业务流程设计' },
  { file: 'ui-prototype.html',        title: '页面结构与原型' },

  { section: '二 · 核心设计' },
  { file: 'auth-design.html',         title: '授权验证与权限控制' },
  { file: 'app-authz-design.html',    title: '应用与授权管理设计' },
  { file: 'nginx-config.html',        title: 'Nginx 代理与动态配置' },
  { file: 'nginx-agent.html',         title: 'Nginx Agent 设计' },
  { file: 'database-design.html',     title: '数据库设计与 ER 图' },
  { file: 'backend-design.html',      title: 'Django 后端工程结构' },
  { file: 'frontend-design.html',     title: '前端工程结构' },
  { file: 'api-reference.html',       title: 'RESTful API 接口文档' },
  { file: 'monitor-audit-design.html', title: '监控、日志与系统管理' },

  { section: '三 · 交付与运维' },
  { file: 'deploy.html',              title: '部署方案与部署文档' },
  { file: 'ops.html',                 title: '运维文档' },
  { file: 'test-cases.html',          title: '核心业务测试用例' },
  { file: 'dev-plan.html',            title: '实施计划' },
  { file: 'doc-guide.html',           title: '文档中心指南' },
];
