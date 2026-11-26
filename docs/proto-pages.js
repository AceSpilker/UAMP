/* ============================================================
   proto-pages.js —— 页面原型的“页面清单”
   组成：
   - MENU   管理后台的菜单树（与 function-architecture.html“后台菜单与权限映射”一致）
   - PAGES  每个页面的规格：检索项、列、行内操作、手机卡片、表单、详情，以及用哪个组件渲染
   - X      新增页面用到的示例数据（应用、授权码等共用数据在 proto.js 的 D 里）
   - EN     这些页面用到的英文文案（并进 proto.js 的词典）
   改某个页面的字段 = 改这里对应的规格；通用列表页（PC 的 pc-page、手机的 m-page）按规格渲染，
   结构特殊的页面（工作台、Nginx 配置、系统参数等）各自有模板，这里只登记用哪个组件。
   ============================================================ */
(function () {
  'use strict';

  /* ---------- 后台菜单 ---------- */
  var MENU = [
    { key: 'dashboard', title: '工作台', icon: 'Odometer', tone: 'indigo', vicon: 'wap-home-o',
      items: [{ key: 'dashboard', title: '平台概览', route: '/admin/dashboard' }] },
    { key: 'app', title: '应用管理', icon: 'Grid', tone: 'cyan', vicon: 'apps-o',
      items: [{ key: 'app-list', title: '应用列表', route: '/admin/app/list' },
              { key: 'app-group', title: '应用分组', route: '/admin/app/group' },
              { key: 'app-menu', title: '应用菜单管理', route: '/admin/app/menu' }] },
    { key: 'auth', title: '授权管理', icon: 'Key', tone: 'violet', vicon: 'lock',
      items: [{ key: 'auth-code', title: '授权码管理', route: '/admin/auth/code' },
              { key: 'auth-assign', title: '授权权限分配', route: '/admin/auth/assign' },
              { key: 'auth-usage', title: '授权使用记录', route: '/admin/auth/usage' }] },
    { key: 'proxy', title: '代理管理', icon: 'Connection', tone: 'amber', vicon: 'exchange',
      items: [{ key: 'proxy-rule', title: '代理规则管理', route: '/admin/proxy/rule' },
              { key: 'proxy-nginx', title: 'Nginx 配置管理', route: '/admin/proxy/nginx' },
              { key: 'proxy-publish', title: '配置发布记录', route: '/admin/proxy/publish' },
              { key: 'proxy-history', title: '配置历史版本', route: '/admin/proxy/history' }] },
    { key: 'monitor', title: '运行监控', icon: 'DataLine', tone: 'green', vicon: 'chart-trending-o',
      items: [{ key: 'monitor-health', title: '应用健康检查', route: '/admin/monitor/health' },
              { key: 'monitor-nginx', title: 'Nginx 服务状态', route: '/admin/monitor/nginx' },
              { key: 'monitor-access-log', title: '访问日志', route: '/admin/monitor/access-log' }] },
    { key: 'system', title: '系统管理', icon: 'Setting', tone: 'pink', vicon: 'setting-o',
      items: [{ key: 'system-admin', title: '管理员管理', route: '/admin/system/admin' },
              { key: 'system-role', title: '角色权限', route: '/admin/system/role' },
              { key: 'system-config', title: '系统参数', route: '/admin/system/config' },
              { key: 'system-operation-log', title: '操作日志', route: '/admin/system/operation-log' }] }
  ];

  /* ---------- 状态标签：文字 + 色调（色调对应 proto.css 的 .st-*） ---------- */
  var TAG = {
    ok: { text: '正常', tone: 'ok' }, bad: { text: '异常', tone: 'bad' }, none: { text: '未检测', tone: 'mute' },
    checking: { text: '检查中', tone: 'info' },
    on: { text: '已启用', tone: 'ok' }, off: { text: '已停用', tone: 'mute' },
    published: { text: '已发布', tone: 'published' }, pending: { text: '待发布', tone: 'pending' },
    conflict: { text: '有冲突', tone: 'bad' }, disabled: { text: '未启用', tone: 'mute' },
    success: { text: '成功', tone: 'ok' }, failed: { text: '失败', tone: 'bad' },
    rolled: { text: '已回滚', tone: 'warn' }, skipped: { text: '未发布', tone: 'mute' },
    passed: { text: '通过', tone: 'ok' },
    current: { text: '当前生效', tone: 'ok' },
    manual: { text: '手动', tone: 'info' }, auto: { text: '自动', tone: 'info' },
    builtin: { text: '内置', tone: 'info' }, custom: { text: '自定义', tone: 'warn' },
    allow: { text: '允许', tone: 'ok' }, unauthorized: { text: '未登录', tone: 'bad' },
    forbidden: { text: '无权限', tone: 'warn' }, error: { text: '服务错误', tone: 'bad' },
    running: { text: '运行中', tone: 'ok' }, reachable: { text: '可达', tone: 'ok' },
    master: { text: 'master', tone: 'info' }, worker: { text: 'worker', tone: 'mute' },
    super: { text: '超级管理员', tone: 'info' },
    mute: { text: '待启用', tone: 'mute' }
  };
  function col(key, label, type, extra) { return Object.assign({ key: key, label: label, type: type || 'text' }, extra || {}); }
  function fld(label, key, extra) { return Object.assign({ label: label, key: key }, extra || {}); }
  function act(label, key, extra) { return Object.assign({ label: label, key: key }, extra || {}); }
  function opt(label, value) { return { label: label, value: value == null ? label : value }; }

  var STATUS_OPTIONS = [opt('全部状态', ''), opt('已启用', 'on'), opt('已停用', 'off')];

  /* ---------- 应用图标：真实项目里是探测后转存成 base64 的图片，这里用内联 SVG 模拟 ---------- */
  function favicon(c1, c2, glyph) {
    var svg = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64"><defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1">' +
      '<stop offset="0" stop-color="' + c1 + '"/><stop offset="1" stop-color="' + c2 + '"/></linearGradient></defs>' +
      '<rect width="64" height="64" rx="16" fill="url(#g)"/>' + glyph + '</svg>';
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  }
  var GLYPH = {
    bars: '<rect x="14" y="34" width="9" height="16" rx="2" fill="#fff" opacity=".82"/><rect x="27.5" y="22" width="9" height="28" rx="2" fill="#fff" opacity=".92"/><rect x="41" y="14" width="9" height="36" rx="2" fill="#fff"/>',
    line: '<path d="M14 46 26 32 36 38 50 18" fill="none" stroke="#fff" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/><circle cx="50" cy="18" r="4.5" fill="#fff"/>',
    check: '<path d="M18 33 28 43 46 21" fill="none" stroke="#fff" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>',
    shield: '<path d="M32 11 49 18v14c0 10.5-7 17.8-17 21-10-3.2-17-10.5-17-21V18Z" fill="#fff" opacity=".94"/><path d="M24 32.5 30 38.5 41 25" fill="none" stroke="#16a34a" stroke-width="4.6" stroke-linecap="round" stroke-linejoin="round"/>',
    chip: '<rect x="21" y="21" width="22" height="22" rx="6" fill="#fff" opacity=".94"/><g stroke="#fff" stroke-width="3.4" stroke-linecap="round"><path d="M26 21v-6M32 21v-6M38 21v-6M26 43v6M32 43v6M38 43v6M21 26h-6M21 32h-6M21 38h-6M43 26h6M43 32h6M43 38h6"/></g><rect x="27.5" y="27.5" width="9" height="9" rx="3" fill="#7c3aed"/>',
    /* 重新探测之后换成的新图标（演示"应用换了图标，平台跟着更新"） */
    ring: '<circle cx="32" cy="32" r="13" fill="none" stroke="#fff" stroke-width="6"/><circle cx="32" cy="32" r="4.5" fill="#fff"/>'
  };
  var FAV = {
    data: favicon('#6366f1', '#4338ca', GLYPH.bars), analysis: favicon('#06b6d4', '#2563eb', GLYPH.line),
    task: favicon('#f59e0b', '#f97316', GLYPH.check), trace: favicon('#22c55e', '#16a34a', GLYPH.shield),
    device: favicon('#a855f7', '#7c3aed', GLYPH.chip),
    alt: favicon('#f43f5e', '#f59e0b', GLYPH.ring)
  };

  /* ---------- 权限点目录：与 auth-design.html 的权限点表一致（模块:资源:动作，共 53 个） ----------
     l 是界面上显示的名字，c 是权限点编码；角色的权限集合就是编码数组 */
  var ACT = { list: '列表', view: '详情', create: '新增', update: '编辑', delete: '删除', enable: '启用 / 停用',
    reissue: '重新签发', extend: '延期', assign: '授权分配', 'revoke-session': '强制下线', export: '导出',
    validate: '校验', publish: '发布', rollback: '回滚', reload: '重载', check: '立即检查', 'reset-password': '重置密码' };
  function pc(prefix, acts, labels) {
    return acts.split(' ').map(function (a) { return { l: (labels && labels[a]) || ACT[a] || a, c: prefix + ':' + a }; });
  }
  var PERMS = [
    { key: 'app', name: '应用管理', groups: [
      { name: '应用', items: pc('app:application', 'list view create update delete enable') },
      { name: '分组', items: pc('app:group', 'list create update delete') },
      { name: '门户菜单', items: pc('app:menu', 'view update') }] },
    { key: 'auth', name: '授权管理', groups: [
      { name: '授权码', items: pc('auth:code', 'list view create update delete enable reissue extend assign revoke-session', { enable: '启用 / 禁用' }) },
      { name: '使用记录', items: pc('auth:usage', 'list export') }] },
    { key: 'proxy', name: '代理管理', groups: [
      { name: '代理规则', items: pc('proxy:rule', 'list create update delete enable') },
      { name: 'Nginx 配置', items: pc('nginx:config', 'view validate publish rollback reload') },
      { name: '错误日志', items: pc('nginx:log', 'view') }] },
    { key: 'monitor', name: '运行监控', groups: [
      { name: '健康检查', items: pc('monitor:health', 'view check') },
      { name: 'Nginx 状态', items: pc('monitor:nginx', 'view') },
      { name: '访问日志', items: pc('monitor:access-log', 'list export') }] },
    { key: 'system', name: '系统管理', groups: [
      { name: '管理员', items: pc('system:admin', 'list create update delete enable reset-password', { enable: '启用 / 禁用' }) },
      { name: '角色', items: pc('system:role', 'list create update delete') },
      { name: '系统参数', items: pc('system:config', 'view update') },
      { name: '操作日志', items: pc('audit:operation-log', 'list') }] }
  ];
  function codesOf(mods) { var out = []; mods.forEach(function (m) { m.groups.forEach(function (g) { g.items.forEach(function (p) { out.push(p.c); }); }); }); return out; }
  var ALL_CODES = codesOf(PERMS);
  function byMod(keys) { return codesOf(PERMS.filter(function (m) { return keys.indexOf(m.key) >= 0; })); }
  /* 预置角色各拿到哪些权限点 */
  var ROLE_PERMS = {
    SUPER_ADMIN: ALL_CODES,
    ADMIN: ALL_CODES.filter(function (c) { return c.indexOf('system:admin:') !== 0 && c.indexOf('system:role:') !== 0; }),
    OPS: byMod(['proxy', 'monitor']).concat(['app:application:list', 'app:application:view', 'app:menu:view']),
    AUDITOR: ['app:application:list', 'app:application:view', 'auth:code:list', 'auth:code:view', 'auth:usage:list',
      'monitor:health:view', 'monitor:nginx:view', 'monitor:access-log:list', 'audit:operation-log:list']
  };

  /* ---------- 示例数据 ---------- */
  var X = {
    /* 应用图标：图标地址 ico、来源 src（auto 自动探测 / manual 手工上传 / none 没有）、探测时间、是否自动更新 */
    appIcons: {
      1: { ico: FAV.data, src: 'auto', at: '2026-11-25 20:01:12', auto: true },
      2: { ico: FAV.analysis, src: 'auto', at: '2026-11-25 20:01:13', auto: true },
      3: { ico: FAV.task, src: 'auto', at: '2026-11-25 20:01:15', auto: true },
      4: { ico: FAV.trace, src: 'manual', at: '2026-11-20 10:32:40', auto: false },
      5: { ico: FAV.device, src: 'auto', at: '2026-11-25 20:01:16', auto: false },
      6: { ico: '', src: 'none', at: '2026-11-15 09:42:20', auto: true }
    },

    groups: [
      { id: 1, code: 'DATA_MGMT', name: '数据管理', ico: FAV.data, appCount: 2, sort: 10, active: true,  builtin: true,  desc: '数据类业务系统', by: 'admin', at: '2026-10-08 10:12:30' },
      { id: 2, code: 'BIZ_MGMT',  name: '业务管理', ico: FAV.task,  appCount: 2, sort: 20, active: true,  builtin: true,  desc: '日常业务系统', by: 'admin', at: '2026-10-08 10:12:30' },
      { id: 3, code: 'OPS_TOOL',  name: '运维工具', ico: FAV.device, appCount: 0, sort: 30, active: true,  builtin: true,  desc: '运维与发布工具', by: 'admin', at: '2026-10-08 10:12:30' },
      { id: 4, code: 'DEV_TOOL',  name: '开发工具', ico: '',        appCount: 0, sort: 40, active: false, builtin: true,  desc: '研发与测试工具', by: 'admin', at: '2026-10-08 10:12:30' },
      { id: 5, code: 'OTHER',     name: '其他应用', ico: '',        appCount: 2, sort: 50, active: true,  builtin: true,  desc: '未归类的应用', by: 'admin', at: '2026-10-08 10:12:30' },
      { id: 6, code: 'PARTNER',   name: '合作伙伴', ico: '',        appCount: 0, sort: 60, active: true,  builtin: false, desc: '对外合作方使用的系统', by: 'lina', at: '2026-11-12 15:20:08' }
    ],

    /* 代理规则：主规则 + 追加路径的规则 */
    rules: [
      { id: 1, name: '数据管理系统-主入口', app: '数据管理系统', appCode: 'DATA_SYS', path: '/data', scheme: 'http', host: '10.0.0.11', port: 8081, tpath: '/', mode: 'strip', ws: false, active: true, cfg: 'pending', primary: true },
      { id: 2, name: '数据分析系统-主入口', app: '数据分析系统', appCode: 'ANALYSIS_SYS', path: '/analysis', scheme: 'http', host: '10.0.0.12', port: 8082, tpath: '/analysis/', mode: 'keep', ws: false, active: true, cfg: 'published', primary: true },
      { id: 3, name: '任务管理系统-主入口', app: '任务管理系统', appCode: 'TASK_SYS', path: '/task', scheme: 'http', host: '10.0.0.13', port: 8083, tpath: '/', mode: 'strip', ws: true, active: true, cfg: 'pending', primary: true },
      { id: 4, name: '质量追溯系统-主入口', app: '质量追溯系统', appCode: 'TRACE_SYS', path: '/trace', scheme: 'http', host: '10.0.0.14', port: 8084, tpath: '/', mode: 'strip', ws: false, active: true, cfg: 'published', primary: true },
      { id: 5, name: '质量追溯-附件下载', app: '质量追溯系统', appCode: 'TRACE_SYS', path: '/trace-files', scheme: 'https', host: 'files.example.lan', port: 8443, tpath: '/attach/', mode: 'strip', ws: false, active: true, cfg: 'published', primary: false },
      { id: 6, name: '设备台账-主入口', app: '设备台账', appCode: 'DEVICE_SYS', path: '/device', scheme: 'http', host: '10.0.0.15', port: 8085, tpath: '/', mode: 'strip', ws: false, active: true, cfg: 'published', primary: true },
      { id: 7, name: '旧报表系统-主入口', app: '旧报表系统', appCode: 'REPORT_SYS', path: '/report', scheme: 'http', host: '10.0.0.16', port: 8086, tpath: '/', mode: 'strip', ws: false, active: false, cfg: 'disabled', primary: true }
    ],

    /* 授权使用记录：每次验证一行 */
    usage: [
      { id: 1, at: '2026-11-26 09:41:12', name: '合作伙伴-A', hint: 'ABCD-****', result: 'success', reason: '—', ip: '10.20.14.36', device: 'Chrome 131 · Windows 11', session: '20481' },
      { id: 2, at: '2026-11-26 09:38:47', name: '临时-测试', hint: 'IJKL-****', result: 'failed', reason: '授权码尚未启用', ip: '10.20.9.12', device: 'Safari 18 · macOS', session: '' },
      { id: 3, at: '2026-11-26 09:35:02', name: '合作方-B', hint: 'EFGH-****', result: 'failed', reason: '授权码已过期', ip: '172.16.4.28', device: 'Edge 131 · Windows 10', session: '' },
      { id: 4, at: '2026-11-26 09:12:30', name: '供应商-甲', hint: 'QRST-****', result: 'success', reason: '—', ip: '10.20.31.7', device: 'WeChat 8.0 · iOS 18', session: '20479' },
      { id: 5, at: '2026-11-26 08:57:19', name: '—', hint: 'ZZZZ-****', result: 'failed', reason: '授权码不存在或输入有误', ip: '10.20.55.101', device: 'Chrome 131 · Windows 11', session: '' },
      { id: 6, at: '2026-11-26 08:40:55', name: '合作伙伴-C', hint: 'CDEF-****', result: 'failed', reason: '在线会话数已达上限', ip: '192.168.8.44', device: 'Chrome 130 · macOS', session: '' },
      { id: 7, at: '2026-11-26 08:20:03', name: '合作伙伴-D', hint: 'CDEF-****', result: 'success', reason: '—', ip: '10.20.14.52', device: 'Firefox 133 · Windows 11', session: '20462' },
      { id: 8, at: '2026-11-26 07:55:41', name: '运维-值班', hint: 'VWXY-****', result: 'success', reason: '—', ip: '10.20.2.6', device: 'Chrome 131 · Windows 11', session: '20458' },
      { id: 9, at: '2026-11-26 07:31:27', name: '测试-联调', hint: 'MNOP-****', result: 'failed', reason: '验证失败次数过多', ip: '10.20.60.18', device: 'Chrome 131 · Windows 11', session: '' },
      { id: 10, at: '2026-11-26 07:02:15', name: '合作方-E', hint: 'QRST-****', result: 'success', reason: '—', ip: '172.16.4.31', device: 'Safari 18 · macOS', session: '20441' }
    ],

    /* 健康检查：每个启用中的应用一行，trend 是最近 12 次的耗时（毫秒），bad 表示那一次失败 */
    health: [
      { id: 1, status: 'ok', http: 200, latency: 12, failed: 0, at: '2026-11-26 09:41:02', trend: [14, 12, 15, 11, 13, 12, 16, 12, 11, 14, 12, 12] },
      { id: 2, status: 'bad', http: 502, latency: 0, failed: 4, at: '2026-11-26 09:41:03', trend: [38, 41, 0, 0, 0, 0], badAt: '2026-11-26 09:17:03', error: 'upstream prematurely closed connection' },
      { id: 3, status: 'ok', http: 200, latency: 35, failed: 0, at: '2026-11-26 09:41:03', trend: [32, 35, 29, 41, 36, 33, 38, 30, 35, 34, 31, 35] },
      { id: 4, status: 'ok', http: 200, latency: 21, failed: 0, at: '2026-11-26 09:41:04', trend: [20, 22, 19, 24, 21, 20, 23, 21, 18, 22, 21, 21] },
      { id: 5, status: 'ok', http: 200, latency: 18, failed: 0, at: '2026-11-26 09:41:04', trend: [19, 17, 21, 18, 16, 20, 18, 17, 19, 18, 18, 18] }
    ],

    /* Nginx 服务状态 */
    ngx: {
      version: '1.27.3', startedAt: '2026-10-21 03:12:08', upDays: 36, reloadAt: '2026-11-25 20:00:13', reloads: 48,
      fragVer: 'v23', fragHash: '9f2c4d1e…', fragAt: '2026-11-25 20:00:13', drift: false,
      procs: [
        { pid: 1, role: 'master', started: '2026-10-21 03:12:08', cpu: '0.0 %', mem: '4.2 MB', ppid: '—' },
        { pid: 31, role: 'worker', started: '2026-11-25 20:00:13', cpu: '0.3 %', mem: '18.6 MB', ppid: 1 },
        { pid: 32, role: 'worker', started: '2026-11-25 20:00:13', cpu: '0.2 %', mem: '17.9 MB', ppid: 1 },
        { pid: 33, role: 'worker', started: '2026-11-25 20:00:13', cpu: '0.1 %', mem: '16.4 MB', ppid: 1 },
        { pid: 34, role: 'worker', started: '2026-11-25 20:00:13', cpu: '0.4 %', mem: '19.1 MB', ppid: 1 }
      ],
      errlog: [
        '2026/11/26 09:17:03 [error] 31#31: *184203 upstream prematurely closed connection while reading response header from upstream, client: 10.20.14.36, server: uamp.example.com, request: "GET /analysis/api/dashboard HTTP/1.1", upstream: "http://10.0.0.12:8082/analysis/api/dashboard", host: "10.0.0.12:8082"',
        '2026/11/26 09:17:02 [warn] 32#32: *184196 an upstream response is buffered to a temporary file /var/cache/uamp/proxy_temp/3/02/0000001203 while reading upstream, client: 10.20.14.36, request: "GET /trace-files/export?id=88 HTTP/1.1"',
        '2026/11/26 08:40:55 [info] 33#33: *183910 client 10.20.14.36 closed keepalive connection',
        '2026/11/26 07:55:41 [error] 34#34: *183422 auth_request unexpected status: 502 while sending to subrequest "/_uamp/auth", client: 10.20.2.6, server: uamp.example.com, request: "GET /device/ HTTP/1.1"',
        '2026/11/26 07:55:40 [alert] 1#1: *183422 socket() failed (24: Too many open files) while connecting to upstream'
      ]
    },

    /* 访问日志 */
    access: [
      { id: 1, at: '2026-11-26 09:41:20', app: '数据管理系统', session: '20481', code: '合作伙伴-A', ip: '10.20.14.36', method: 'GET', path: '/data/list?page=2&size=20', status: 200, ms: 38, result: 'allow' },
      { id: 2, at: '2026-11-26 09:41:18', app: '质量追溯系统', session: '20479', code: '供应商-甲', ip: '10.20.31.7', method: 'POST', path: '/trace/api/batch/validate', status: 200, ms: 126, result: 'allow' },
      { id: 3, at: '2026-11-26 09:41:12', app: '数据分析系统', session: '20462', code: '合作伙伴-D', ip: '10.20.14.52', method: 'GET', path: '/analysis/api/dashboard', status: 502, ms: 1004, result: 'error' },
      { id: 4, at: '2026-11-26 09:40:58', app: '任务管理系统', session: '20481', code: '合作伙伴-A', ip: '10.20.14.36', method: 'GET', path: '/task/ws', status: 101, ms: 60123, result: 'allow' },
      { id: 5, at: '2026-11-26 09:40:31', app: '—', session: '', code: '—', ip: '10.20.99.5', method: 'GET', path: '/data/list', status: 401, ms: 2, result: 'unauthorized' },
      { id: 6, at: '2026-11-26 09:39:47', app: '设备台账', session: '20458', code: '运维-值班', ip: '10.20.2.6', method: 'GET', path: '/device/assets/export', status: 200, ms: 842, result: 'allow' },
      { id: 7, at: '2026-11-26 09:38:52', app: '质量追溯系统', session: '20441', code: '合作方-E', ip: '172.16.4.31', method: 'GET', path: '/trace/', status: 403, ms: 3, result: 'forbidden' },
      { id: 8, at: '2026-11-26 09:37:15', app: '任务管理系统', session: '20462', code: '合作伙伴-D', ip: '10.20.14.52', method: 'GET', path: '/task/api/tasks?owner=me', status: 200, ms: 57, result: 'allow' }
    ],

    admins: [
      { id: 1, username: 'admin', name: '平台管理员', roles: ['超级管理员'], active: true, super: true, lastAt: '2026-11-26 09:30:12', lastIp: '10.20.14.8', email: 'admin@example.com', phone: '' },
      { id: 2, username: 'zhangwei', name: '张伟', roles: ['普通管理员'], active: true, super: false, lastAt: '2026-11-25 18:02:44', lastIp: '10.20.14.36', email: 'zhangwei@example.com', phone: '138****2201' },
      { id: 3, username: 'lina', name: '李娜', roles: ['运维管理员', '普通管理员'], active: true, super: false, lastAt: '2026-11-26 08:11:05', lastIp: '10.20.9.12', email: 'lina@example.com', phone: '139****7730' },
      { id: 4, username: 'wangfang', name: '王芳', roles: ['审计员'], active: false, super: false, lastAt: '2026-11-02 16:40:21', lastIp: '10.20.31.7', email: 'wangfang@example.com', phone: '' },
      { id: 5, username: 'chenjie', name: '陈杰', roles: ['普通管理员'], active: true, super: false, lastAt: '2026-11-24 11:27:53', lastIp: '172.16.4.28', email: '', phone: '137****0912' }
    ],

    roles: [
      { id: 1, code: 'SUPER_ADMIN', name: '超级管理员', desc: '拥有全部权限，内置且不可修改', admins: 1, builtin: true, perms: ROLE_PERMS.SUPER_ADMIN },
      { id: 2, code: 'ADMIN', name: '普通管理员', desc: '日常运营所需的权限，权限可调整', admins: 3, builtin: true, perms: ROLE_PERMS.ADMIN },
      { id: 3, code: 'OPS', name: '运维管理员', desc: '代理规则、Nginx 配置与运行监控', admins: 1, builtin: false, perms: ROLE_PERMS.OPS },
      { id: 4, code: 'AUDITOR', name: '审计员', desc: '只读：日志与状态查询', admins: 1, builtin: false, perms: ROLE_PERMS.AUDITOR }
    ],

    perms: PERMS,

    /* 系统参数：按分组 */
    configs: [
      { key: 'platform', name: '平台信息', items: [
        { key: 'platform.name', value: 'UAMP 统一应用管理平台', type: 'string', label: '平台名称', desc: '显示在门户与后台' },
        { key: 'platform.name_en', value: '', type: 'string', label: '英文名称', desc: '为空时英文界面也显示中文' },
        { key: 'platform.logo', value: '', type: 'string', label: '平台 Logo 地址', desc: '留空显示首字母图标' },
        { key: 'platform.default_locale', value: 'zh-CN', type: 'string', label: '默认界面语言', desc: 'zh-CN / en-US；用户自己切换过的以浏览器记住的为准', options: ['zh-CN', 'en-US'] },
        { key: 'platform.icp_number', value: '辽ICP备2026003691号-2', type: 'string', label: 'ICP 备案号', desc: '显示在页脚；留空则不显示' },
        { key: 'platform.icp_link', value: 'https://beian.miit.gov.cn/', type: 'string', label: '工信部备案系统地址', desc: '' },
        { key: 'platform.police_record_number', value: '辽公网安备21021102002074号', type: 'string', label: '公安备案号', desc: '显示在页脚；留空则不显示' },
        { key: 'platform.police_record_url', value: 'https://beian.mps.gov.cn/#/query/webSearch?code=21021102002074', type: 'string', label: '公安备案系统查询地址', desc: '' },
        { key: 'platform.domain', value: 'https://uamp.example.com', type: 'string', label: '平台域名', desc: '用于 Origin 校验与跳转地址生成，必须是 https:// 开头' },
        { key: 'portal.default_page', value: '/portal', type: 'string', label: '门户默认页面', desc: '验证成功后的默认页面' }
      ] },
      { key: 'session', name: '会话', items: [
        { key: 'session.default_duration_minutes', value: '10080', type: 'int', label: '默认会话时长（分钟）', desc: '只影响之后新建的授权码' },
        { key: 'session.max_duration_minutes', value: '525600', type: 'int', label: '会话时长上限（分钟）', desc: '调小后已有的更长时长保持不变' },
        { key: 'session.renew_enabled', value: 'true', type: 'bool', label: '自动续期', desc: '关闭后会话按“登录时间 + 会话时长”到期' }
      ] },
      { key: 'authcode', name: '授权码策略', items: [
        { key: 'authcode.prefix', value: 'UAMP', type: 'string', label: '授权码默认前缀', desc: '' },
        { key: 'authcode.custom_enabled', value: 'true', type: 'bool', label: '允许自定义授权码', desc: '' },
        { key: 'authcode.verify_fail_limit', value: '10', type: 'int', label: '验证失败次数上限', desc: '按来源 IP 计数' },
        { key: 'authcode.verify_fail_window_minutes', value: '5', type: 'int', label: '失败计数窗口（分钟）', desc: '' },
        { key: 'authcode.verify_lock_minutes', value: '15', type: 'int', label: '达到上限后的封禁时长（分钟）', desc: '' }
      ] },
      { key: 'security', name: '登录与访问限制', items: [
        { key: 'security.admin_login_fail_limit', value: '5', type: 'int', label: '后台登录失败次数上限', desc: '' },
        { key: 'security.admin_login_lock_minutes', value: '10', type: 'int', label: '后台账号锁定时长（分钟）', desc: '' },
        { key: 'security.admin_ip_allowlist', value: '[]', type: 'json', label: '后台 IP 白名单', desc: 'JSON 数组，支持 CIDR；空表示不限制' },
        { key: 'security.ip_blocklist', value: '[]', type: 'json', label: 'IP 黑名单', desc: 'JSON 数组；命中的 IP 不能访问平台' }
      ] },
      { key: 'nginx', name: 'Nginx', items: [
        { key: 'nginx.upstream_allowlist', value: '["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8"]', type: 'json', label: '代理目标允许网段', desc: '必须是 Agent 硬边界的子集，保存时校验' },
        { key: 'nginx.upstream_domain_allowlist', value: '[]', type: 'json', label: '允许的代理目标域名后缀', desc: 'JSON 数组；空表示不允许域名目标' },
        { key: 'nginx.reserved_paths', value: '["/admin", "/portal", "/static", "/api", "/_uamp", "/healthz", "/readyz", "/favicon.ico", "/robots.txt"]', type: 'json', label: '应用不可使用的访问路径', desc: 'JSON 数组，可在默认基础上增加' },
        { key: 'system.nginx_paths', value: '{"conf": "/etc/nginx/uamp", "binary": "/usr/sbin/nginx"}', type: 'json', label: 'Nginx 路径', desc: '只读。来自 Agent 所在环境', readonly: true }
      ] },
      { key: 'log', name: '日志与健康检查', items: [
        { key: 'log.access_retention_days', value: '90', type: 'int', label: '访问日志保留天数', desc: '到期后打删除标记，不物理删除' },
        { key: 'log.operation_retention_days', value: '365', type: 'int', label: '操作日志保留天数', desc: '到期后打删除标记' },
        { key: 'log.usage_retention_days', value: '180', type: 'int', label: '授权使用记录保留天数', desc: '到期后打删除标记' },
        { key: 'log.session_retention_days', value: '90', type: 'int', label: '已结束会话记录保留天数', desc: '到期后打删除标记' },
        { key: 'health.check_interval_seconds', value: '60', type: 'int', label: '健康检查间隔（秒）', desc: '范围 10–3600；下次调度起生效' },
        { key: 'health.timeout_seconds', value: '5', type: 'int', label: '单次探测超时（秒）', desc: '' },
        { key: 'health.failure_threshold', value: '2', type: 'int', label: '连续失败判定异常的次数', desc: '' },
        { key: 'health.record_retention_days', value: '7', type: 'int', label: '正常检查记录保留天数', desc: '' },
        { key: 'health.anomaly_retention_days', value: '180', type: 'int', label: '异常检查记录保留天数', desc: '' }
      ] },
      { key: 'app', name: '应用图标', items: [
        { key: 'app.icon_auto_probe_enabled', value: 'true', type: 'bool', label: '每日自动重新探测图标', desc: '每天 03:40 对“自动探测”来源的应用重新探测，图标有变化时更新' },
        { key: 'app.icon_probe_timeout_seconds', value: '6', type: 'int', label: '单次探测的总时限（秒）', desc: '范围 2–15' }
      ] },
      { key: 'system', name: '系统信息', items: [
        { key: 'system.version', value: 'V1.1', type: 'string', label: '系统版本', desc: '只读', readonly: true }
      ] }
    ],

    oplog: [
      { id: 1, at: '2026-11-26 09:30:12', admin: 'admin', module: 'system', action: 'admin.login', target: '—', result: 'success', ip: '10.20.14.8', ms: 212, desc: '登录成功', params: { username: 'admin' } },
      { id: 2, at: '2026-11-26 09:26:40', admin: 'admin', module: 'app', action: 'app.icon.probe', target: 'DATA_SYS', result: 'success', ip: '10.20.14.8', ms: 1830, desc: '重新探测图标：图标已更新', params: { app_id: 12, icon_hash_before: '3c91…', icon_hash_after: '9a07…' } },
      { id: 3, at: '2026-11-25 20:00:12', admin: 'admin', module: 'nginx', action: 'nginx.publish', target: 'v23', result: 'success', ip: '10.20.14.8', ms: 1804, desc: '发布配置 v23 · 34 条规则', params: { rules_hash: '7b31…', confirmed: true } },
      { id: 4, at: '2026-11-25 19:41:03', admin: 'admin', module: 'nginx', action: 'nginx.validate', target: '—', result: 'failed', ip: '10.20.14.8', ms: 1642, desc: '校验失败：uamp.conf 第 118 行语法错误', params: { rules_hash: 'c50e…' } },
      { id: 5, at: '2026-11-25 16:22:40', admin: 'lina', module: 'proxy', action: 'proxy.rule.update', target: '3', result: 'success', ip: '10.20.9.12', ms: 86, desc: '编辑代理规则：读取超时 60s → 120s', params: { read_timeout: 120, changed_fields: ['read_timeout'] } },
      { id: 6, at: '2026-11-25 14:05:27', admin: 'zhangwei', module: 'auth', action: 'auth.code.create', target: '13', result: 'success', ip: '10.20.14.36', ms: 104, desc: '生成授权码 1 个：运维-值班', params: { kind: 'generated', name: '运维-值班', count: 1, session_duration_minutes: 480 } },
      { id: 7, at: '2026-11-25 11:48:03', admin: 'lina', module: 'app', action: 'app.group.sort', target: '—', result: 'success', ip: '10.20.9.12', ms: 41, desc: '调整分组排序', params: { orders: [{ id: 6, sort: 60 }] } },
      { id: 8, at: '2026-11-25 10:30:56', admin: 'zhangwei', module: 'system', action: 'admin.login', target: '—', result: 'failed', ip: '10.20.99.5', ms: 0, desc: '登录失败：用户名或密码错误', params: { username: 'zhangwei' } },
      { id: 9, at: '2026-11-24 16:20:45', admin: 'admin', module: 'nginx', action: 'nginx.publish', target: 'v22', result: 'failed', ip: '10.20.14.8', ms: 6312, desc: '发布后健康检查失败，自动回滚到 v21', params: { rules_hash: '18ad…', confirmed: true } },
      { id: 10, at: '2026-11-24 09:12:19', admin: 'wangfang', module: 'system', action: 'admin.disable', target: '5', result: 'success', ip: '10.20.31.7', ms: 58, desc: '停用管理员：chenjie', params: { admin_id: 5 } }
    ]
  };

  /* 各页面的表单默认值 */
  var FORM = {
    group: { name: '数据管理', code: 'DATA_MGMT', desc: '数据类业务系统', sort: 10, active: true },
    rule: { name: '质量追溯-移动端', app: '质量追溯系统', path: '/trace-m', scheme: 'http', host: '10.0.0.14', port: 8084, tpath: '/', mode: 'strip', ws: false, hostHeader: 'platform', cookiePath: true, ct: 5, rt: 60, st: 60, remark: '' },
    admin: { username: 'zhaolei', name: '赵磊', roles: ['普通管理员'], email: 'zhaolei@example.com', phone: '', pwd: '' },
    role: { code: 'VIEWER', name: '只读用户', desc: '只能查看应用与授权码', perms: ['app:application:list', 'app:application:view', 'auth:code:list'] }
  };

  var rulesTarget = function (r) { return r.scheme + '://' + r.host + ':' + r.port; };

  /* ---------- 页面规格 ----------
     pc / m：PC 与手机各用哪个组件渲染。没写的用通用列表页（pc-page / m-page）。 */
  var PAGES = {

    'dashboard': { title: '工作台', pc: 'dashboard-page', m: 'm-dashboard' },

    'app-list': {
      title: '应用列表', pc: 'app-list-page', m: 'm-page',
      search: { kw: { placeholder: '名称 / 编码 / 访问路径' }, fields: [
        { key: 'group', type: 'select', label: '所属分组', placeholder: '全部分组', width: 140,
          options: function () { return [opt('全部分组', '')].concat(X.groups.filter(function (g) { return g.active; }).map(function (g) { return opt(g.name); })); } },
        { key: 'state', type: 'select', label: '启用状态', placeholder: '全部状态', width: 130, options: STATUS_OPTIONS }
      ] },
      create: '新增应用',
      columns: [
        col('name', '应用', 'app', { minWidth: 210, keys: { sub: 'code' } }),
        col('path', '访问路径', 'mono', { minWidth: 110 }),
        col('group', '所属分组', 'text', { minWidth: 100 }),
        col('health', '健康状态', 'tag', { map: { ok: TAG.ok, bad: TAG.bad, none: TAG.none }, minWidth: 92 }),
        col('latPct', '响应耗时', 'bar', { minWidth: 130, unit: 'latency' }),
        col('cfg', '配置状态', 'tag', { map: { published: TAG.published, pending: TAG.pending, off: TAG.disabled }, minWidth: 92 }),
        col('enabled', '启用', 'switch', { width: 76 })
      ],
      rowActions: [act('代理配置', 'rules'), act('检查', 'check'), act('更多', 'more', { items: [
        act('编辑', 'edit'), act('重新探测图标', 'probe'), act('启用 / 禁用', 'toggle'), act('删除', 'delete', { danger: true })] })],
      card: { title: 'name', sub: 'code', ico: true, tag: { key: 'cfg', map: { published: TAG.published, pending: TAG.pending, off: TAG.disabled } }, fields: [
        fld('访问路径', 'path', { mono: true }), fld('分组', 'group'), fld('健康', 'healthLabel'), fld('耗时', 'latency')] },
      form: { title: '新增应用', editTitle: '编辑应用', sections: [
        { title: '基本信息', fields: [
          { key: 'name', label: '应用名称', type: 'text', required: true, placeholder: '例如：数据管理系统', span: true },
          { key: 'code', label: '应用编码', type: 'text', required: true, placeholder: '唯一，创建后不可修改', span: true, mono: true, createOnly: true },
          { key: 'group', label: '所属分组', type: 'select', required: true, placeholder: '选择分组', span: true,
            options: function () { return X.groups.filter(function (g) { return g.active; }).map(function (g) { return opt(g.name); }); } },
          { key: 'desc', label: '一句话描述', type: 'textarea', placeholder: '显示在门户卡片上', span: true },
          { key: 'icon', label: '应用图标', type: 'icon-probe', span: true }] },
        { title: '接入配置', fields: [
          { key: 'path', label: '访问路径', type: 'text', required: true, placeholder: '/data', span: true, mono: true,
            tip: 'ok', tipText: '格式正确，与现有规则无冲突' },
          { key: 'target', label: '目标服务', type: 'text', required: true, placeholder: 'http://10.0.0.11:8081', span: true, mono: true },
          { key: 'mode', label: '转发模式', type: 'radio', value: 'strip', options: [opt('剥离前缀', 'strip'), opt('保留前缀', 'keep')], span: true,
            tip: '剥离前缀：应用部署在根路径时使用；保留前缀：应用部署在子路径时使用' },
          { key: 'ws', label: 'WebSocket', type: 'switch', value: false, tip: '应用使用 WebSocket 时开启，读超时自动取 3600 秒' },
          { key: 'enabled', label: '启用', type: 'switch', value: true }] } ] },
      formInit: function () { return { name: '数据管理系统', code: 'DATA_SYS', group: '数据管理', desc: '业务数据的录入、查询与维护', path: '/data', target: 'http://10.0.0.11:8081', mode: 'strip', ws: false, enabled: true }; },
      formMap: function (r) { return { icon: r.id, group: r.group, target: 'http://10.0.0.1' + r.id + ':808' + r.id }; },
      rows: function (D, x) {
        return D.apps.map(function (a) {
          var h = X.health.filter(function (r) { return r.id === a.id; })[0];
          var ic = X.appIcons[a.id];
          return { id: a.id, name: a.name, code: a.code, ico: ic.ico, tone: a.tone, path: a.path, group: a.group, desc: a.desc, health: a.health,
            healthLabel: (TAG[a.health] || {}).text, enabled: a.enabled, cfg: a.cfg, latency: a.latency || '—', latPct: a.latPct, iconSrc: ic.src };
        });
      }
    },

    'app-group': {
      title: '应用分组',
      search: { kw: { placeholder: '搜索分组名称 / 编码' }, fields: [
        { key: 'active', type: 'select', label: '状态', placeholder: '全部状态', width: 130, options: STATUS_OPTIONS }] },
      create: '新增分组',
      toolbar: [act('调整排序', 'sort', { plain: true })],
      columns: [
        col('name', '分组', 'app', { minWidth: 160, keys: { sub: 'code' } }),
        col('appCount', '应用数', 'num', { width: 72 }),
        col('desc', '描述', 'text', { minWidth: 110 }),
        col('sort', '排序', 'num', { width: 64 }),
        col('active', '状态', 'switch', { width: 72 }),
        col('builtin', '类型', 'tag', { width: 76, map: { true: TAG.builtin, false: TAG.custom } }),
        col('at', '创建时间', 'time', { width: 170 }),
        col('by', '创建人', 'text', { width: 72 })
      ],
      rowActions: [act('上移', 'up'), act('下移', 'down'), act('编辑', 'edit'), act('删除', 'delete', { danger: true })],
      deleteHint: '组内须没有应用；内置分组不可删除。',
      card: { title: 'name', sub: 'code', ico: true, tag: { key: 'builtin', map: { true: TAG.builtin, false: TAG.custom } }, fields: [
        fld('应用数', 'appCount'), fld('排序', 'sort'), fld('状态', 'activeLabel'), fld('创建人', 'by')] },
      form: { title: '新增分组', editTitle: '编辑分组', sections: [
        { title: '基本信息', fields: [
          { key: 'name', label: '分组名称', type: 'text', required: true, placeholder: '例如：数据管理', span: true },
          { key: 'code', label: '分组编码', type: 'text', required: true, placeholder: '唯一，创建后不可修改', span: true, mono: true },
          { key: 'desc', label: '一句话描述', type: 'textarea', placeholder: '显示在分组说明里', span: true },
          { key: 'sort', label: '排序', type: 'number', value: 10, tip: '数字越小越靠前' },
          { key: 'active', label: '启用状态', type: 'switch', value: true } ] } ] },
      formInit: function () { return FORM.group; },
      rows: function (D, x) {
        return x.groups.map(function (g) {
          return Object.assign({}, g, { builtinKey: g.builtin, activeLabel: g.active ? TAG.on.text : TAG.off.text });
        });
      }
    },

    'app-menu': { title: '应用菜单管理', pc: 'pc-menu', m: 'm-menu' },

    'auth-code': {
      title: '授权码管理', pc: 'auth-code-page', m: 'm-page',
      search: { kw: { placeholder: '名称 / 授权码前缀' }, fields: [
        { key: 'status', type: 'select', label: '状态', placeholder: '全部状态', width: 130,
          options: [opt('全部状态', ''), opt('正常', 'ok'), opt('7 天内过期', 'soon'), opt('已过期', 'bad'), opt('待启用', 'mute')] }] },
      create: '生成授权码',
      toolbar: [act('授权权限分配', 'assign', { plain: true })],
      columns: [
        col('name', '授权码', 'sub', { minWidth: 180, keys: { sub: 'mask' } }),
        col('status', '状态', 'tag', { map: { ok: TAG.ok, soon: { text: '7 天内过期', tone: 'soon' }, bad: TAG.bad, mute: TAG.mute }, width: 110 }),
        col('valid', '有效期至', 'time', { width: 120 }),
        col('used', '使用 / 上限', 'text', { width: 110, fmt: function (r) { return r.used + ' / ' + (r.limit || '不限'); } }),
        col('online', '在线 / 并发', 'text', { width: 110, fmt: function (r) { return r.online + ' / ' + (r.concurrent || '不限'); } }),
        col('duration', '会话时长', 'text', { width: 100 }),
        col('kind', '生成方式', 'tag', { width: 90, map: { true: TAG.custom, false: TAG.auto } })
      ],
      rowActions: [act('延期', 'extend'), act('更多', 'more', { items: [
        act('编辑', 'edit'), act('授权应用', 'apps'), act('重新签发', 'reissue'), act('提前失效', 'expire'), act('强制下线', 'kick'), act('启用 / 禁用', 'toggle'), act('删除', 'delete', { danger: true })] })],
      deleteHint: '删除后该授权码的全部会话立即失效，授权关联一并移除；历史使用记录保留。',
      form: { title: '生成授权码', editTitle: '编辑授权码', sections: [
        { title: '生成方式', fields: [
          { key: 'kind', label: '方式', type: 'radio', value: 'generated', options: [opt('系统生成', 'generated'), opt('自定义', 'custom')], createOnly: true },
          { key: 'prefix', label: '前缀', type: 'text', value: 'UAMP', placeholder: '默认取系统参数', mono: true, createOnly: true },
          { key: 'count', label: '数量', type: 'number', value: 1, min: 1, max: 100, tip: '一次最多 100 个，共用同一套设置', createOnly: true },
          { key: 'custom', label: '自定义授权码', type: 'text', placeholder: '自动转大写，8–32 位字母数字', span: true, mono: true, createOnly: true }] },
        { title: '基本信息', fields: [
          { key: 'name', label: '名称', type: 'text', required: true, placeholder: '例如：合作伙伴-F', span: true },
          { key: 'remark', label: '备注', type: 'textarea', placeholder: '选填', span: true }] },
        { title: '会话与限制', fields: [
          { key: 'duration', label: '会话时长', type: 'select', value: '7 天',
            options: function () { return ['2 小时', '12 小时', '1 天', '7 天', '30 天'].map(function (d) { return opt(d); }); },
            tip: '用它登录后持续使用会一直在线，超过时长没有任何操作才需要重新验证' },
          { key: 'startAt', label: '生效时间', type: 'datetime', value: '2026-11-27 09:00' },
          { key: 'endAt', label: '结束时间', type: 'datetime', value: '2026-12-27 09:00' },
          { key: 'limit', label: '最大使用次数', type: 'number', value: 0, min: 0, tip: '0 表示不限' },
          { key: 'concurrent', label: '最大并发会话', type: 'number', value: 0, min: 0, tip: '0 表示不限' }] } ] },
      formInit: function () { return { name: '合作伙伴-F', remark: '', duration: '7 天', limit: 0, concurrent: 5 }; },
      formMap: function (c) { return { kind: c.custom ? 'custom' : 'generated', name: c.name, duration: c.duration, limit: c.limit, concurrent: c.concurrent }; },
      card: { title: 'name', sub: 'mask', tag: { key: 'status', map: { ok: TAG.ok, soon: { text: '7 天内过期', tone: 'soon' }, bad: TAG.bad, mute: TAG.mute } }, fields: [
        fld('有效期至', 'valid'), fld('会话时长', 'duration'), fld('已用/上限', 'usage'), fld('在线/并发', 'onlineTxt')] },
      rows: function (D) {
        return D.codes.map(function (c) {
          return Object.assign({}, c, { kind: !!c.custom, usage: c.used + ' / ' + (c.limit || '不限'), onlineTxt: c.online + ' / ' + (c.concurrent || '不限') });
        });
      }
    },

    'auth-assign': { title: '授权权限分配', pc: 'assign-page', m: 'm-assign' },

    'auth-usage': {
      title: '授权使用记录',
      search: { kw: { placeholder: '授权码名称 / 掩码 / IP' }, fields: [
        { key: 'result', type: 'select', label: '结果', placeholder: '全部结果', width: 120, options: [opt('全部结果', ''), opt('成功', 'success'), opt('失败', 'failed')] },
        { key: 'reason', type: 'select', label: '原因', placeholder: '全部原因', width: 170,
          options: [opt('全部原因', '')].concat(X.usage.filter(function (u) { return u.result === 'failed'; }).map(function (u) { return opt(u.reason); })) },
        { key: 'range', type: 'range', label: '时间范围', required: true }] },
      toolbar: [act('导出 CSV', 'export', { plain: true })],
      listTitle: '验证记录',
      columns: [
        col('at', '时间', 'time', { width: 170 }),
        col('name', '授权码', 'sub', { minWidth: 150, keys: { sub: 'hint' } }),
        col('result', '结果', 'tag', { map: { success: TAG.success, failed: TAG.failed }, width: 72 }),
        col('reason', '原因', 'text', { minWidth: 140 }),
        col('ip', '来源 IP', 'mono', { width: 116 }),
        col('device', '设备', 'text', { minWidth: 150 }),
        col('session', '会话', 'mono', { width: 64 })
      ],
      rowActions: [act('查看会话', 'session')],
      card: { title: 'name', sub: 'at', tag: { key: 'result', map: { success: TAG.success, failed: TAG.failed } }, fields: [
        fld('原因', 'reason', { wide: true }), fld('来源 IP', 'ip', { mono: true }), fld('设备', 'device', { wide: true })] },
      rows: function (D, x) { return x.usage; }
    },

    'proxy-rule': {
      title: '代理规则管理',
      search: { kw: { placeholder: '规则名称 / 访问路径 / 目标地址' }, fields: [
        { key: 'app', type: 'select', label: '应用', placeholder: '全部应用', width: 160,
          options: function () { return [opt('全部应用', '')].concat(X.rules.map(function (r) { return r.app; }).filter(function (v, i, a) { return a.indexOf(v) === i; }).map(function (n) { return opt(n); })); } },
        { key: 'cfg', type: 'select', label: '配置状态', placeholder: '全部状态', width: 130,
          options: [opt('全部状态', ''), opt('已发布', 'published'), opt('待发布', 'pending'), opt('未启用', 'disabled')] }] },
      create: '新增规则',
      columns: [
        col('name', '规则名称', 'sub', { minWidth: 170, keys: { sub: 'app' } }),
        col('path', '访问路径', 'mono', { minWidth: 110 }),
        col('target', '目标服务', 'mono', { minWidth: 170, fmt: function (r) { return rulesTarget(r); } }),
        col('mode', '转发模式', 'text', { width: 92, fmt: function (r) { return r.mode === 'strip' ? '剥离前缀' : '保留前缀'; } }),
        col('ws', 'WebSocket', 'tag', { width: 92, map: { true: { text: '已开启', tone: 'info' }, false: { text: '—', tone: 'mute' } } }),
        col('active', '启用', 'switch', { width: 70 }),
        col('cfg', '配置状态', 'tag', { width: 88, map: { published: TAG.published, pending: TAG.pending, conflict: TAG.conflict, disabled: TAG.disabled } })
      ],
      rowActions: [act('编辑', 'edit'), act('冲突检测', 'detect'), act('更多', 'more', { items: [
        act('启用 / 停用', 'toggle'), act('删除', 'delete', { danger: true })] })],
      deleteHint: '删除后该路径不再可访问，需要重新发布配置才会在 Nginx 上生效；规则内容保留在配置历史里。',
      card: { title: 'name', sub: 'app', tag: { key: 'cfg', map: { published: TAG.published, pending: TAG.pending, conflict: TAG.conflict, disabled: TAG.disabled } }, fields: [
        fld('访问路径', 'path', { mono: true }), fld('目标服务', 'target'), fld('转发模式', 'modeLabel'), fld('启用', 'activeLabel')] },
      form: { title: '新增代理规则', editTitle: '编辑代理规则', sections: [
        { title: '基本信息', fields: [
          { key: 'name', label: '规则名称', type: 'text', required: true, placeholder: '写入配置注释，1–50 个字符', span: true },
          { key: 'app', label: '所属应用', type: 'select', required: true, placeholder: '选择应用', span: true,
            options: function () { return X.rules.map(function (r) { return r.app; }).filter(function (v, i, a) { return a.indexOf(v) === i; }).map(function (n) { return opt(n); }); } },
          { key: 'path', label: '访问路径', type: 'text', required: true, placeholder: '/trace-m', span: true, mono: true,
            tip: 'ok', tipText: '格式正确，与现有规则无冲突' }] },
        { title: '目标服务', fields: [
          { key: 'scheme', label: '协议', type: 'select', value: 'http', options: [opt('http'), opt('https')], noVal: true },
          { key: 'host', label: '目标地址', type: 'text', required: true, placeholder: '10.0.0.14', mono: true },
          { key: 'port', label: '端口', type: 'number', value: 8080 },
          { key: 'tpath', label: '目标路径', type: 'text', value: '/', mono: true, tip: '仅“剥离前缀”模式生效' }] },
        { title: '转发设置', fields: [
          { key: 'mode', label: '转发模式', type: 'radio', value: 'strip', options: [opt('剥离前缀', 'strip'), opt('保留前缀', 'keep')], span: true,
            tip: '剥离前缀：应用部署在根路径时使用；保留前缀：应用部署在子路径时使用' },
          { key: 'ws', label: 'WebSocket', type: 'switch', value: false, tip: '应用使用 WebSocket 时开启，读超时自动取 3600 秒' },
          { key: 'hostHeader', label: 'Host 头', type: 'select', value: 'platform', options: [opt('平台域名', 'platform'), opt('上游地址', 'upstream')] },
          { key: 'cookiePath', label: '改写 Cookie 路径', type: 'switch', value: true },
          { key: 'ct', label: '连接超时（秒）', type: 'number', value: 5 },
          { key: 'rt', label: '读取超时（秒）', type: 'number', value: 60 },
          { key: 'st', label: '发送超时（秒）', type: 'number', value: 60 },
          { key: 'remark', label: '备注', type: 'textarea', placeholder: '选填', span: true }] } ] },
      formInit: function () { return FORM.rule; },
      rows: function (D, x) {
        return x.rules.map(function (r) {
          return Object.assign({}, r, {
            target: rulesTarget(r), modeLabel: r.mode === 'strip' ? '剥离前缀' : '保留前缀', activeLabel: r.active ? TAG.on.text : TAG.off.text });
        });
      }
    },

    'proxy-nginx': { title: 'Nginx 配置管理', pc: 'nginx-page', m: 'm-nginx' },

    'proxy-publish': {
      title: '配置发布记录',
      search: { kw: { placeholder: '版本号 / 操作人' }, fields: [
        { key: 'way', type: 'select', label: '触发方式', placeholder: '全部方式', width: 120, options: [opt('全部方式', ''), opt('手动', '手动'), opt('自动回滚后重试', '自动')] },
        { key: 'result', type: 'select', label: '结果', placeholder: '全部结果', width: 120,
          options: [opt('全部结果', ''), opt('成功', '成功'), opt('未发布', '未发布'), opt('已回滚', '已回滚')] },
        { key: 'range', type: 'range', label: '时间范围' }] },
      listTitle: '发布记录',
      columns: [
        col('time', '时间', 'time', { width: 170 }),
        col('ver', '版本', 'main', { width: 70, mono: true }),
        col('way', '触发方式', 'text', { width: 92 }),
        col('by', '操作人', 'text', { width: 84 }),
        col('check', '校验结果', 'tag', { width: 88, map: { '通过': TAG.passed, '失败': TAG.failed } }),
        col('result', '发布结果', 'tag', { width: 92, map: { '成功': TAG.success, '未发布': TAG.skipped, '已回滚': TAG.rolled } }),
        col('cost', '耗时', 'num', { width: 76 }),
        col('rolled', '说明', 'text', { minWidth: 220 })
      ],
      rowActions: [act('查看详情', 'detail')],
      detail: { title: '发布详情', keys: { title: 'ver', sub: 'time' }, rows: [
        fld('版本', 'ver'), fld('触发方式', 'way'), fld('操作人', 'by'), fld('校验结果', 'check'), fld('发布结果', 'result'),
        fld('耗时', 'cost'), fld('规则数', 'rules'), fld('内容哈希', 'hash', { mono: true }) ],
        json: { label: '分步结果（steps）', value: function (r) { return { validate: r.check === '通过' ? 'passed' : 'failed', backup: r.result === '未发布' ? 'skipped' : 'passed', publish: r.result === '成功' ? 'passed' : (r.result === '已回滚' ? 'passed' : 'skipped'), verify: r.result === '成功' ? 'passed' : (r.result === '已回滚' ? 'failed' : 'skipped'), rollback: r.result === '已回滚' ? 'passed' : 'skipped' }; } },
        note: '说明' },
      card: { title: 'ver', sub: 'time', tag: { key: 'result', map: { '成功': TAG.success, '未发布': TAG.skipped, '已回滚': TAG.rolled } }, fields: [
        fld('操作人', 'by'), fld('触发方式', 'way'), fld('校验', 'check'), fld('耗时', 'cost'), fld('说明', 'rolled', { wide: true })] },
      rows: function (D) {
        return D.publishLogs.map(function (r, i) { return Object.assign({}, r, { rules: i < 2 ? 34 : 33, hash: i === 0 ? '9f2c4d1e8b73a05c' : 'c50e93b21a7f6d48' }); });
      }
    },

    'proxy-history': {
      title: '配置历史版本',
      listTitle: '版本列表',
      columns: [
        col('ver', '版本', 'main', { width: 90, mono: true }),
        col('rules', '规则数', 'num', { width: 90 }),
        col('size', '大小', 'text', { width: 100, fmt: function (r) { return (r.rules * 0.62).toFixed(1) + ' KB'; } }),
        col('time', '发布时间', 'time', { width: 170 }),
        col('by', '发布人', 'text', { width: 100 }),
        col('current', '状态', 'tag', { width: 100, map: { true: TAG.current, false: TAG.off } })
      ],
      rowActions: [act('查看内容', 'content'), act('对比', 'diff'), act('回滚', 'rollback', { disabled: function (r) { return r.current; } })],
      card: { title: 'ver', sub: 'time', tag: { key: 'current', map: { true: TAG.current, false: TAG.off } }, fields: [
        fld('规则数', 'rules'), fld('发布人', 'by'), fld('大小', 'size')] },
      rows: function (D) {
        return D.versions.map(function (v) { return Object.assign({}, v, { size: (v.rules * 0.62).toFixed(1) + ' KB' }); });
      }
    },

    'monitor-health': {
      title: '应用健康检查',
      search: { kw: { placeholder: '应用名称 / 编码' }, fields: [
        { key: 'status', type: 'select', label: '健康状态', placeholder: '全部状态', width: 130,
          options: [opt('全部状态', ''), opt('正常', 'ok'), opt('异常', 'bad'), opt('未检测', 'none')] }] },
      toolbar: [act('全部重新检查', 'recheck', { plain: true })],
      summary: function (D, x) {
        var ok = x.health.filter(function (h) { return h.status === 'ok'; }).length, bad = x.health.filter(function (h) { return h.status === 'bad'; }).length;
        return ['共 5 个', '正常 ' + ok, '异常 ' + bad];
      },
      columns: [
        col('name', '应用', 'app', { minWidth: 170, keys: { sub: 'code' } }),
        col('status', '健康状态', 'tag', { map: { ok: TAG.ok, bad: TAG.bad, none: TAG.none, checking: TAG.checking }, width: 84, tipKey: 'error' }),   /* tipKey：悬停标签时用浏览器原生提示显示最近一次异常 */
        col('http', '状态码', 'mono', { width: 70, fmt: function (r) { return r.http || '—'; } }),
        col('latency', '响应耗时', 'bar', { minWidth: 110 }),
        col('trend', '最近 12 次', 'spark', { width: 120 }),
        col('failed', '连续失败', 'num', { width: 80 }),
        col('at', '最近检查', 'time', { width: 170 }),
      ],
      rowActions: [act('立即检查', 'check'), act('检查记录', 'records')],
      detail: { title: '检查记录', keys: { title: 'name', sub: 'code' }, rows: [
        fld('健康状态', 'statusLabel'), fld('状态码', 'httpTxt'), fld('响应耗时', 'latencyTxt'), fld('连续失败', 'failed'),
        fld('最近检查', 'at'), fld('最近异常', 'error')] },
      card: { title: 'name', sub: 'code', ico: true, tag: { key: 'status', map: { ok: TAG.ok, bad: TAG.bad, none: TAG.none, checking: TAG.checking } }, fields: [
        fld('状态码', 'httpTxt'), fld('响应耗时', 'latencyTxt'), fld('连续失败', 'failed'), fld('最近检查', 'at', { wide: true }), fld('最近异常', 'error', { wide: true })] },
      rows: function (D, x) {
        return D.apps.filter(function (a) { return a.enabled; }).map(function (a) {
          var h = x.health.filter(function (r) { return r.id === a.id; })[0] || { status: 'none' };
          return { id: a.id, name: a.name, code: a.code, ico: X.appIcons[a.id].ico, tone: a.tone, status: h.status, statusLabel: TAG[h.status].text, http: h.http || 0,
            httpTxt: h.status === 'none' ? '—' : String(h.http), latency: h.latency, latencyTxt: h.status === 'ok' ? h.latency + ' ms' : '—', latPct: h.latency,
            trend: h.trend || [], failed: h.failed || 0, at: h.at || '从未', error: h.status === 'bad' ? h.error : '—' };
        });
      }
    },

    'monitor-nginx': { title: 'Nginx 服务状态', pc: 'pc-ngx', m: 'm-ngx' },

    'monitor-access-log': {
      title: '访问日志',
      search: { kw: { placeholder: '会话 ID / IP / 路径前缀' }, fields: [
        { key: 'app', type: 'select', label: '应用', placeholder: '全部应用', width: 160,
          options: function () { return [opt('全部应用', '')].concat(X.access.map(function (r) { return r.app; }).filter(function (v, i, a) { return v !== '—' && a.indexOf(v) === i; }).map(function (n) { return opt(n); })); } },
        { key: 'method', type: 'select', label: '方法', placeholder: '全部方法', width: 110, options: [opt('全部方法', ''), opt('GET'), opt('POST'), opt('PUT'), opt('DELETE')] },
        { key: 'statusGroup', type: 'select', label: '状态码', placeholder: '全部', width: 110,
          options: [opt('全部', ''), opt('2xx', '2'), opt('4xx', '4'), opt('5xx', '5')] },
        { key: 'range', type: 'range', label: '时间范围', required: true }] },
      toolbar: [act('导出 CSV', 'export', { plain: true, tip: '单次最多 10 万行' })],
      listTitle: '访问记录',
      columns: [
        col('at', '时间', 'time', { width: 170 }),
        col('app', '应用', 'text', { minWidth: 90 }),
        col('session', '会话', 'mono', { width: 58 }),
        col('code', '授权码', 'text', { minWidth: 90 }),
        col('ip', '来源 IP', 'mono', { width: 100 }),
        col('path', '请求', 'mono', { minWidth: 190, fmt: function (r) { return r.method + ' ' + r.path; } }),
        col('status', '状态码', 'tag', { width: 70, map: { 200: TAG.ok, 101: TAG.ok, 401: TAG.unauthorized, 403: TAG.forbidden, 502: TAG.error } }),
        col('ms', '耗时', 'num', { width: 70, fmt: function (r) { return r.ms + ' ms'; } }),
        col('result', '结果', 'tag', { width: 84, map: { allow: TAG.allow, unauthorized: TAG.unauthorized, forbidden: TAG.forbidden, error: TAG.error } })
      ],
      card: { title: 'title', sub: 'at', tag: { key: 'status', map: { 200: TAG.ok, 101: TAG.ok, 401: TAG.unauthorized, 403: TAG.forbidden, 502: TAG.error } }, fields: [
        fld('应用', 'app'), fld('会话', 'session'), fld('来源 IP', 'ip', { mono: true }), fld('耗时', 'msTxt'), fld('结果', 'resultLabel')] },
      rows: function (D, x) {
        return x.access.map(function (r) {
          return Object.assign({}, r, { title: r.method + ' ' + r.path, msTxt: r.ms + ' ms', session: r.session || '—', code: r.code, resultLabel: TAG[r.result].text });
        });
      }
    },

    'system-admin': {
      title: '管理员管理',
      search: { kw: { placeholder: '用户名 / 显示名' }, fields: [
        { key: 'active', type: 'select', label: '状态', placeholder: '全部状态', width: 130, options: STATUS_OPTIONS }] },
      create: '新增管理员',
      columns: [
        col('username', '管理员', 'user', { minWidth: 200, keys: { sub: 'name' } }),
        col('roles', '角色', 'tags', { minWidth: 180 }),
        col('lastAt', '最近登录', 'time', { width: 170 }),
        col('lastIp', '登录 IP', 'mono', { width: 130 }),
        col('active', '状态', 'switch', { width: 80 })
      ],
      rowActions: [act('编辑', 'edit'), act('重置密码', 'reset'), act('更多', 'more', { items: [
        act('启用 / 禁用', 'toggle'), act('删除', 'delete', { danger: true })] })],
      deleteHint: '不能删除自己；超级管理员不可删除。删除后该账号的会话立即失效，历史操作日志保留。',
      card: { title: 'username', sub: 'name', avatar: true, tag: { key: 'active', map: { true: TAG.on, false: TAG.off } }, fields: [
        fld('角色', 'rolesTxt', { wide: true }), fld('最近登录', 'lastAt', { wide: true }), fld('登录 IP', 'lastIp', { mono: true })] },
      form: { title: '新增管理员', editTitle: '编辑管理员', sections: [
        { title: '账号信息', fields: [
          { key: 'username', label: '用户名', type: 'text', required: true, placeholder: '登录用，创建后不可修改', span: true },
          { key: 'name', label: '显示名', type: 'text', required: true, placeholder: '例如：张伟' },
          { key: 'roles', label: '角色', type: 'multiselect', required: true, placeholder: '可多选', span: true,
            options: function () { return X.roles.map(function (r) { return opt(r.name, r.code); }); }, value: ['ADMIN'] },
          { key: 'email', label: '邮箱', type: 'text', placeholder: '选填' },
          { key: 'phone', label: '手机号', type: 'text', placeholder: '选填' },
          { key: 'pwd', label: '初始密码', type: 'password', placeholder: '至少 10 位，包含字母与数字', span: true, createOnly: true }] } ] },
      formInit: function () { return FORM.admin; },
      rows: function (D, x) {
        return x.admins.map(function (a) { return Object.assign({}, a, { rolesTxt: a.roles.join('、') }); });
      }
    },

    'system-role': {
      title: '角色权限',
      search: { kw: { placeholder: '角色名称 / 编码' }, fields: [] },
      create: '新增角色',
      columns: [
        col('code', '角色', 'sub', { minWidth: 190, keys: { sub: 'code', main: 'name' } }),
        col('desc', '描述', 'text', { minWidth: 240 }),
        col('count', '权限数', 'num', { width: 90 }),
        col('admins', '使用人数', 'num', { width: 90 }),
        col('builtin', '类型', 'tag', { width: 90, map: { true: TAG.builtin, false: TAG.custom } })
      ],
      rowActions: [act('编辑', 'edit'), act('复制', 'copy'), act('删除', 'delete', { danger: true, disabled: function (r) { return r.builtin; } })],
      deleteHint: '内置角色不可删除；仍有管理员使用的角色不可删除。',
      card: { title: 'name', sub: 'code', tag: { key: 'builtin', map: { true: TAG.builtin, false: TAG.custom } }, fields: [
        fld('描述', 'desc', { wide: true }), fld('权限数', 'count'), fld('使用人数', 'admins')] },
      form: { title: '新增角色', editTitle: '编辑角色', sections: [
        { title: '基本信息', fields: [
          { key: 'code', label: '角色编码', type: 'text', required: true, placeholder: '大写字母与下划线，创建后不可修改', span: true, mono: true, createOnly: true },
          { key: 'name', label: '角色名称', type: 'text', required: true, placeholder: '例如：只读用户', span: true },
          { key: 'desc', label: '描述', type: 'textarea', placeholder: '选填', span: true }] },
        { title: '权限', fields: [
          { key: 'perms', label: '权限点', type: 'perm-tree', value: [], tip: '内置的超级管理员拥有全部权限，不可修改；管理员有多个角色时权限取并集' }] } ] },
      formInit: function () { return FORM.role; },
      rows: function (D, x) {
        return x.roles.map(function (r) { return Object.assign({}, r, { count: r.perms.length }); });
      }
    },

    'system-config': { title: '系统参数', pc: 'pc-config', m: 'm-config' },

    'system-operation-log': {
      title: '操作日志',
      search: { kw: { placeholder: '管理员 / 操作对象' }, fields: [
        { key: 'module', type: 'select', label: '模块', placeholder: '全部模块', width: 120,
          options: [opt('全部模块', '')].concat(X.perms.map(function (m) { return opt(m.name, m.key); })) },
        { key: 'result', type: 'select', label: '结果', placeholder: '全部结果', width: 120, options: [opt('全部结果', ''), opt('成功', 'success'), opt('失败', 'failed')] },
        { key: 'range', type: 'range', label: '时间范围' }] },
      listTitle: '操作记录',
      columns: [
        col('at', '时间', 'time', { width: 170 }),
        col('admin', '管理员', 'text', { width: 84 }),
        col('moduleName', '模块', 'text', { width: 96 }),
        col('action', '操作', 'mono', { minWidth: 136 }),
        col('target', '对象', 'mono', { width: 96 }),
        col('desc', '说明', 'text', { minWidth: 150 }),
        col('result', '结果', 'tag', { width: 72, map: { success: TAG.success, failed: TAG.failed } }),
        col('ip', '来源 IP', 'mono', { width: 110 }),
      ],
      rowActions: [act('查看详情', 'detail')],
      detail: { title: '操作详情', keys: { title: 'action', sub: 'at' }, rows: [
        fld('管理员', 'admin'), fld('模块', 'moduleName'), fld('操作', 'action', { mono: true }), fld('操作对象', 'target'),
        fld('结果', 'result'), fld('来源 IP', 'ip', { mono: true }), fld('耗时', 'ms'), fld('追踪号', 'trace') ],
        json: { label: '请求参数（密码、令牌等已脱敏）', value: function (r) { return r.params; } },
        note: 'desc' },
      card: { title: 'action', sub: 'at', tag: { key: 'result', map: { success: TAG.success, failed: TAG.failed } }, fields: [
        fld('管理员', 'admin'), fld('模块', 'moduleName'), fld('对象', 'target'), fld('说明', 'desc', { wide: true })] },
      rows: function (D, x) {
        return x.oplog.map(function (r, i) {
          var m = x.perms.filter(function (p) { return p.key === r.module; })[0];
          return Object.assign({}, r, { moduleName: m ? m.name : r.module, trace: 'tr-' + (0x9f20 + i * 37).toString(16) });
        });
      }
    }
  };

  /* 不在左侧菜单里、但每张后台页面都要有的两个页面 */
  PAGES.error = { title: '错误页', pc: 'pc-error', m: 'm-error' };
  /* 门户与管理员登录：PC 沿用原来手写的页面，手机是 Vant 版本 */
  PAGES['portal-verify'] = { title: '授权验证', pc: 'portal-verify-pc', m: 'm-verify' };
  PAGES['portal-home'] = { title: '应用门户', pc: 'portal-home-pc', m: 'm-portal' };
  PAGES['admin-login'] = { title: '管理员登录', pc: 'admin-login-pc', m: 'm-login' };

  /* ---------- 英文文案：这些页面用到的中文 → 英文，并入 proto.js 的词典 ---------- */
    /* EN:BEGIN */
  /* 英文词条（键是界面上出现的中文原文，逐字一致）。带数字的句子写成规则，在 proto.js 的 EN_RULES 里 */
  var EN = {
    "# ===== UAMP 自动生成的代理片段 · 请勿手工修改": "# ===== UAMP auto-generated proxy snippet · do not edit by hand",
    "# 任务管理系统 TASK_SYS": "# Task Management System TASK_SYS",
    "# 数据管理系统 DATA_SYS": "# Data Management System DATA_SYS",
    "# 质量追溯系统 TRACE_SYS": "# Quality Tracing System TRACE_SYS",
    "# 质量追溯系统 TRACE_SYS · 附件下载": "# Quality Tracing System TRACE_SYS · downloads",
    "0 表示不限": "0 = unlimited",
    "Host 头": "Host header",
    "ICP 备案号": "ICP filing number",
    "IP 黑名单": "IP blacklist",
    "JSON 数组，可在默认基础上增加": "JSON array; extends the defaults",
    "JSON 数组，支持 CIDR；空表示不限制": "JSON array, CIDR supported; empty = no limit",
    "JSON 数组；命中的 IP 不能访问平台": "JSON array; listed IPs cannot access the platform",
    "JSON 数组；空表示不允许域名目标": "JSON array; empty = no domain targets allowed",
    "Nginx 状态": "Nginx status",
    "Nginx 路径": "Nginx path",
    "Nginx 配置": "Nginx config",
    "error.log 尾部": "Tail of error.log",
    "master 负责读取配置与管理 worker，worker 处理请求；重载后旧的 worker 会逐个退出": "The master reads the config and manages the workers; workers serve requests. After a reload, old workers exit one by one.",
    "master 进程 PID 1": "master process PID 1",
    "zh-CN / en-US；用户自己切换过的以浏览器记住的为准": "zh-CN / en-US; a choice made by the user is remembered by the browser",
    "一次最多 100 个，共用同一套设置": "Up to 100 at a time, sharing one set of settings",
    "上传图片": "Upload image",
    "上传图片（自动裁成方形，缩到 96×96 以内）": "Upload an image (cropped to a square and scaled to 96×96)",
    "上移": "Up",
    "下移": "Down",
    "不能删除自己；超级管理员不可删除。删除后该账号的会话立即失效，历史操作日志保留。": "You cannot delete yourself, and the super admin cannot be deleted. The account's sessions end immediately; its operation logs are kept.",
    "与当前版本一致": "matches the current version",
    "与线上一致": "matches the live config",
    "为空时英文界面也显示中文": "Shown in Chinese on the English UI when empty",
    "仅“剥离前缀”模式生效": "Only applies in \"strip prefix\" mode",
    "代理目标允许网段": "Allowed target CIDRs",
    "代理规则": "Proxy rule",
    "代理规则、Nginx 配置与运行监控": "Proxy rules, Nginx config and monitoring",
    "任务管理系统-主入口": "Task Management System - main",
    "会话": "Session",
    "会话 ID / IP / 路径前缀": "Session ID / IP / path prefix",
    "会话与限制": "Session & limits",
    "会话时长上限（分钟）": "Max session duration (min)",
    "使用 / 上限": "Used / limit",
    "使用人数": "Admins",
    "使用记录": "Usage",
    "例如：只读用户": "e.g. Read-only user",
    "例如：合作伙伴-F": "e.g. Partner-F",
    "例如：张伟": "e.g. Zhang Wei",
    "例如：数据管理": "e.g. Data",
    "保存修改": "Save changes",
    "保存后缓存立即失效；逐项校验类型与取值范围，一项不合法则整组不保存。修改会记入操作日志（记录修改前后的值）。": "After saving, the cache is invalidated immediately; each value is validated by type and range, and one invalid value rejects the whole group. Changes are written to the operation log (before and after values).",
    "保存授权": "Save authorization",
    "保存本组修改": "Save this group",
    "修改参数": "Edit parameter",
    "值": "Value",
    "停用管理员：chenjie": "Administrator disabled: Chen Jie",
    "健康": "Health",
    "健康检查": "Health check",
    "健康检查间隔（秒）": "Health check interval (s)",
    "允许": "Allowed",
    "允许的代理目标域名后缀": "Allowed target domain suffixes",
    "允许自定义授权码": "Allow custom codes",
    "全部": "All",
    "全部原因": "All reasons",
    "全部应用": "All apps",
    "全部方式": "All triggers",
    "全部方法": "All methods",
    "全部模块": "All modules",
    "全部结果": "All results",
    "全部重新检查": "Re-check all",
    "公安备案号": "Public security filing number",
    "公安备案系统查询地址": "Public security filing lookup URL",
    "关闭后会话按“登录时间 + 会话时长”到期": "When off, a session expires at login time + duration",
    "其": "O",
    "内存": "Memory",
    "内容": "Content",
    "内容哈希": "Content hash",
    "内置": "Built-in",
    "内置的超级管理员拥有全部权限，不可修改；管理员有多个角色时权限取并集": "The built-in Super Admin has every permission and cannot be changed; an admin with several roles gets the union of them",
    "内置角色不可删除；仍有管理员使用的角色不可删除。": "Built-in roles cannot be deleted, nor can roles still assigned to admins.",
    "写入时间": "Written at",
    "写入配置注释，1–50 个字符": "Written into the config comment, 1–50 characters",
    "冲突检测": "Conflict check",
    "分步结果（steps）": "Step results (steps)",
    "分组名称": "Group name",
    "分组编码": "Group code",
    "切换": "Switch",
    "列表": "List",
    "创建人": "Created by",
    "创建时间": "Created at",
    "初始密码": "Initial password",
    "删除后该授权码的全部会话立即失效，授权关联一并移除；历史使用记录保留。": "All sessions of this code end immediately and its app grants are removed; past usage records are kept.",
    "删除后该路径不再可访问，需要重新发布配置才会在 Nginx 上生效；规则内容保留在配置历史里。": "The path stops being accessible; the config must be published again to take effect in Nginx. The rule stays in the config history.",
    "删除确认": "Confirm deletion",
    "到期后打删除标记": "Flagged as deleted when expired",
    "到期后打删除标记，不物理删除": "Flagged as deleted when expired, never physically removed",
    "刷新": "Refresh",
    "剥离前缀：应用部署在根路径时使用；保留前缀：应用部署在子路径时使用": "Strip prefix: for apps deployed at the root path; keep prefix: for apps deployed under a sub-path",
    "加载中…": "Loading…",
    "协议": "Scheme",
    "协议 ": "Scheme",
    "单次探测的总时限（秒）": "Total time limit per probe (s)",
    "单次探测超时（秒）": "Probe timeout (s)",
    "单次最多 10 万行": "Up to 100,000 rows per export",
    "原因": "Reason",
    "参数": "Parameter",
    "发布详情": "Publish details",
    "发送超时（秒）": "Send timeout (s)",
    "只影响之后新建的授权码": "Only affects codes created afterwards",
    "只读": "Read-only",
    "只读。来自 Agent 所在环境": "Read-only. From the Agent host",
    "只读：日志与状态查询": "Read-only: logs and status",
    "可多选": "Multiple allowed",
    "可达": "Reachable",
    "合作伙伴": "Partner",
    "后台 IP 白名单": "Admin IP whitelist",
    "后台登录失败次数上限": "Max admin login failures",
    "后台账号锁定时长（分钟）": "Admin lockout (min)",
    "启动时间": "Started at",
    "启用 / 停用": "Enable / disable",
    "启用 / 禁用": "Enable / disable",
    "回到工作台": "Back to dashboard",
    "回滚确认": "Confirm rollback",
    "图标从应用的访问页面读取，转存到平台数据库；应用以后改了图标，重新探测就会跟着更新。": "The icon is read from the app's page and stored in the platform database. If the app changes its icon later, re-probing picks up the new one.",
    "图标变化时自动更新": "Update automatically when the icon changes",
    "图标已更新": "icon updated",
    "在新标签页打开管理后台登录页": "Open the admin login page in a new tab",
    "在线 / 并发": "Online / concurrent",
    "在线会话数已达上限": "Online session limit reached",
    "基本信息": "Basic info",
    "备注": "Note",
    "大写字母与下划线，创建后不可修改": "Uppercase letters and underscores; cannot be changed after creation",
    "大小": "Size",
    "失败计数窗口（分钟）": "Failure count window (min)",
    "审计员": "Auditor",
    "对外合作方使用的系统": "Systems for external partners",
    "对象": "Target",
    "导出": "Export",
    "导出 CSV": "Export CSV",
    "尚未获取": "Not fetched yet",
    "工信部备案系统地址": "MIIT filing site URL",
    "左右滑动应用行可以上移、下移或移动到其他分组": "Swipe an app row left or right to move it up, down or to another group",
    "已保存：修改已生效": "Saved. Changes are in effect",
    "已保存：新增成功": "Saved. Created",
    "已保存：门户菜单已更新": "Saved. Portal menu updated",
    "已关闭：探测到变化后只在列表里提示": "Off: changes detected by probing are only flagged in the list",
    "已删除（逻辑删除，历史记录仍可追溯）": "Deleted (soft delete; history remains traceable)",
    "已刷新": "Refreshed",
    "已刷新错误日志": "Error log refreshed",
    "已开启": "On",
    "已开启：图标变化时自动更新": "On: the icon updates automatically when it changes",
    "已撤销未保存的修改": "Unsaved changes reverted",
    "已放弃未保存的修改": "Unsaved changes discarded",
    "已有图标": "Icon set",
    "已用/上限": "Used/limit",
    "已结束会话记录保留天数": "Ended-session retention (days)",
    "已触发健康检查，几秒后刷新结果": "Health check triggered; results refresh in a few seconds",
    "平": "Z",
    "平台 Logo 地址": "Platform logo URL",
    "平台信息": "Platform",
    "平台名称": "Platform name",
    "平台域名": "Platform domain",
    "平台管理员": "Platform admin",
    "应用不可使用的访问路径": "Paths apps cannot use",
    "应用使用 WebSocket 时开启，读超时自动取 3600 秒": "Turn on for WebSocket apps; the read timeout becomes 3600 s automatically",
    "应用保存后开始探测": "Probing starts once the app is saved",
    "应用保存后才能探测图标": "Save the app before probing its icon",
    "应用名称": "App name",
    "应用名称 / 编码": "App name / code",
    "应用图标": "App icon",
    "应用数": "Apps",
    "开": "D",
    "开发工具": "Dev Tools",
    "开始时间": "Start time",
    "异常检查记录保留天数": "Failed check retention (days)",
    "张": "Z",
    "张伟": "Zhang Wei",
    "当前账号的角色不包含所需权限。需要访问请联系平台管理员调整角色。": "Your role does not include the permission this page needs. Ask the platform administrator to adjust your role.",
    "必须是 Agent 硬边界的子集，保存时校验": "Must be a subset of the Agent's hard limits; validated on save",
    "所属应用": "App",
    "手动上传": "Uploaded manually",
    "手机号": "Phone",
    "拥有全部权限，内置且不可修改": "All permissions; built-in and locked",
    "按“合作伙伴-A”的授权范围预览，只显示它可访问的应用": "Preview as \"Partner-A\": only the apps it can access are shown",
    "按分组展示参数，内置参数只读": "Parameters by group; built-in ones are read-only",
    "按来源 IP 计数": "Counted by source IP",
    "授权使用记录保留天数": "Code usage retention (days)",
    "授权分配": "Authorization",
    "授权已更新，在线会话下次请求即按新权限判断": "Authorization updated; online sessions use the new permissions on the next request",
    "授权应用": "Authorized apps",
    "授权码不存在或输入有误": "Code not found or mistyped",
    "授权码名称 / 掩码 / IP": "Code name / mask / IP",
    "授权码尚未启用": "Code not enabled yet",
    "授权码已过期": "Code expired",
    "授权码策略": "Code policy",
    "授权码默认前缀": "Default code prefix",
    "排序": "Sort",
    "排序、显隐与分组归属会立即影响所有门户用户的菜单": "Order, visibility and grouping take effect immediately for every portal user",
    "探测完成：已用探测到的图标替换手工上传的图标": "Probe finished: the uploaded icon was replaced by the detected one",
    "探测完成：已获取到应用的图标": "Probe finished: app icon found",
    "探测完成：应用换了图标，已自动更新": "Probe finished: the app changed its icon; updated automatically",
    "接入配置": "Access config",
    "描述": "Description",
    "搜索分组名称 / 编码": "Search group name / code",
    "撤销": "Revert",
    "操作对象": "Target",
    "操作日志保留天数": "Operation log retention (days)",
    "操作记录": "Operations",
    "操作详情": "Operation details",
    "改写 Cookie 路径": "Rewrite cookie path",
    "放弃修改": "Discard",
    "数字越小越靠前": "Smaller numbers come first",
    "数据分析系统-主入口": "Data Analysis System - main",
    "数据管理系统-主入口": "Data Management System - main",
    "数据类业务系统": "Data systems",
    "新增代理规则": "New proxy rule",
    "新增分组": "New group",
    "新增管理员": "New administrator",
    "新增规则": "New rule",
    "新增角色": "New role",
    "方式": "Trigger",
    "方法": "Method",
    "无冲突": "No conflict",
    "无权限": "No access",
    "日常业务系统": "Daily business systems",
    "日常运营所需的权限，权限可调整": "Permissions for daily operations; adjustable",
    "日志与健康检查": "Logs & health checks",
    "旧": "L",
    "旧报表系统-主入口": "Legacy Reports - main",
    "时间范围": "Time range",
    "时间范围：请选择": "Time range: select",
    "显示名": "Display name",
    "显示在分组说明里": "Shown as the group description",
    "显示在门户": "Shown in the portal",
    "显示在门户与后台": "Shown in the portal and admin",
    "显示在门户卡片上": "Shown on the portal card",
    "显示在页脚；留空则不显示": "Shown in the footer; hidden when empty",
    "普通管理员": "General Admin",
    "最大使用次数": "Max uses",
    "最大并发会话": "Max concurrent sessions",
    "最近 1 小时": "Last 1 hour",
    "最近 12 次": "Last 12 checks",
    "最近 12 次检查": "Last 12 checks",
    "最近 24 小时": "Last 24 hours",
    "最近 30 天": "Last 30 days",
    "最近 7 天": "Last 7 days",
    "最近一次重载": "Last reload",
    "最近异常": "Last error",
    "最近登录": "Last login",
    "有冲突": "Conflict found",
    "有未保存的修改": "Unsaved changes",
    "服务": "Service",
    "服务错误": "Server error",
    "未在该应用的页面里找到图标，可以手工上传": "No icon found on the app's page; you can upload one",
    "未归类的应用": "Apps without a group",
    "未检测到（文件内容与发布记录一致）": "Not detected (file matches the publish record)",
    "未登录": "Anonymous",
    "本次变更": "Changes in this publish",
    "权限数": "Permissions",
    "权限点": "Permissions",
    "李": "L",
    "李娜": "Li Na",
    "查看 error.log 尾部": "View the tail of error.log",
    "查看会话": "View session",
    "查看内容": "View content",
    "查看日志": "View log",
    "查看详情": "Details",
    "检查中": "Checking",
    "检查记录": "Check history",
    "模块": "Module",
    "正常检查记录保留天数": "Passed check retention (days)",
    "每天 03:40 对“自动探测”来源的应用重新探测，图标有变化时更新": "Re-probes apps with auto-detected icons every day at 03:40 and updates changed icons",
    "每日自动重新探测图标": "Re-probe icons daily",
    "没有匹配的应用": "No matching apps",
    "没有可显示的应用": "No apps to show",
    "没有更多了": "No more",
    "没有权限": "No permission",
    "没有权限访问这个页面": "You cannot access this page",
    "漂移": "Drift",
    "父进程": "Parent",
    "片段文件": "Snippet file",
    "版本内容": "Version",
    "版本列表": "Versions",
    "版本号 / 操作人": "Version / operator",
    "版本对比": "Compare",
    "状态码": "Status",
    "王": "W",
    "王芳": "Wang Fang",
    "生效时间": "Effective at",
    "生效片段": "Live snippet",
    "用上下按钮调整顺序，改动即时反映到右侧预览": "Use the up / down buttons to reorder; the preview on the right updates immediately",
    "用于 Origin 校验与跳转地址生成，必须是 https:// 开头": "Used for Origin checks and redirect URLs; must start with https://",
    "用它登录后持续使用会一直在线，超过时长没有任何操作才需要重新验证": "Stay signed in while using it; re-verify only after the duration passes with no activity",
    "用户名 / 显示名": "Username / display name",
    "留空显示首字母图标": "Leave empty to show the initial-letter icon",
    "登录 IP": "Login IP",
    "登录与访问限制": "Login & access limits",
    "登录中…": "Signing in…",
    "登录失败：用户名或密码错误": "Login failed: wrong username or password",
    "登录成功": "Signed in",
    "登录用，创建后不可修改": "Used for signing in; cannot be changed after creation",
    "目标地址": "Target host",
    "目标路径": "Target path",
    "研": "R",
    "研发与测试工具": "R&D and testing tools",
    "移动到分组": "Move to group",
    "端口": "Port",
    "管理员": "Administrator",
    "管理员 / 操作对象": "Administrator / target",
    "类型": "Type",
    "系统信息": "System",
    "系统版本": "Version",
    "组内须没有应用；内置分组不可删除。": "The group must be empty; built-in groups cannot be deleted.",
    "结束时间": "End time",
    "结果": "Result",
    "维": "O",
    "编辑代理规则": "Edit proxy rule",
    "编辑分组": "Edit group",
    "编辑应用": "Edit app",
    "编辑授权码": "Edit code",
    "编辑管理员": "Edit administrator",
    "编辑角色": "Edit role",
    "自动": "Auto",
    "自动回滚后重试": "Retry after auto rollback",
    "自动探测": "Auto-detect",
    "自动续期": "Auto-renew",
    "自动转大写，8–32 位字母数字": "Uppercased automatically; 8–32 letters and digits",
    "自定义授权码": "Custom code",
    "至": "to",
    "至少 10 位，包含字母与数字": "At least 10 characters with letters and digits",
    "英文名称": "English name",
    "范围 10–3600；下次调度起生效": "Range 10–3600; applies from the next run",
    "范围 2–15": "Range 2–15",
    "菜单排序与显隐": "Menu order & visibility",
    "规则名称": "Rule name",
    "规则名称 / 访问路径 / 目标地址": "Rule name / path / target",
    "角色": "Role",
    "角色名称": "Role name",
    "角色名称 / 编码": "Role name / code",
    "角色编码": "Role code",
    "设": "E",
    "设备台账-主入口": "Equipment Ledger - main",
    "访问日志保留天数": "Access log retention (days)",
    "访问记录": "Access log",
    "详情": "Details",
    "请检查地址是否正确，或者从左侧菜单重新进入。": "Check the address, or re-enter from the menu on the left.",
    "请检查地址是否正确，或者从菜单重新进入。": "Check the address, or re-enter from the menu.",
    "请求": "Request",
    "请求参数（密码、令牌等已脱敏）": "Request params (passwords and tokens masked)",
    "请输入密码": "Enter password",
    "请输入用户名": "Enter username",
    "读取超时（秒）": "Read timeout (s)",
    "调小后已有的更长时长保持不变": "Existing longer durations stay unchanged after lowering",
    "调整分组排序": "Reorder groups",
    "调整后立即影响所有门户用户的菜单": "Changes apply immediately to every portal user's menu",
    "调整排序": "Reorder",
    "调用 Agent 做暂存校验": "Ask the Agent to validate the staged config",
    "账号信息": "Account",
    "质量追溯-附件下载": "Quality Tracing - downloads",
    "质量追溯系统-主入口": "Quality Tracing System - main",
    "超级管理员": "Super Admin",
    "路径": "Path",
    "转发设置": "Proxy settings",
    "达到上限后的封禁时长（分钟）": "Ban after limit reached (min)",
    "运维与发布工具": "Ops and release tools",
    "运维工具": "Ops Tools",
    "运维管理员": "Ops Admin",
    "运维管理员、普通管理员": "Ops Admin, General Admin",
    "运行状态": "Status",
    "返回上一页": "Go back",
    "返回门户": "Back to portal",
    "还没有图标": "No icon yet",
    "这个分组下没有应用": "No apps in this group",
    "进程": "Process",
    "连接失败": "Connection failed",
    "连接超时（秒）": "Connect timeout (s)",
    "连续失败": "Consecutive failures",
    "连续失败判定异常的次数": "Failures counted as unhealthy",
    "追踪号": "Trace ID",
    "选填": "Optional",
    "选择分组": "Select group",
    "选择应用": "Select apps",
    "选择授权码": "Select codes",
    "选择日期时间": "Select date & time",
    "邮箱": "Email",
    "重新探测": "Re-probe",
    "重新探测图标": "Re-probe icon",
    "重置密码": "Reset password",
    "重载配置": "Reload config",
    "错误日志": "Error log",
    "错误页": "Error pages",
    "门户菜单": "Portal menu",
    "门户预览": "Portal preview",
    "门户默认页面": "Portal landing page",
    "陈": "C",
    "陈杰": "Chen Jie",
    "需要发布": "To publish",
    "需要处理": "Needs attention",
    "页面不存在": "Not found",
    "页面不存在或已被移除": "Page not found or removed",
    "预览将要发布的片段": "Preview the snippet to be published",
    "验证中…": "Verifying…",
    "验证失败次数上限": "Max failed attempts",
    "验证失败次数过多": "Too many failed attempts",
    "验证成功后的默认页面": "Landing page after verification",
    "验证记录": "Verification records",
    "默认会话时长（分钟）": "Default session duration (min)",
    "默认取系统参数": "Defaults to the system parameter",
    "默认界面语言": "Default UI language",
    "（空）": "(empty)",
  };
  /* EN:END */

  window.PROTO_PAGES = { MENU: MENU, PAGES: PAGES, X: X, TAG: TAG, STATUS_OPTIONS: STATUS_OPTIONS, FAV: FAV, EN: EN };
})();
