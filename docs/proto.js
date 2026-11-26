/* ============================================================
   proto.js —— 页面原型（ui-prototype.html）的示例数据与挂载逻辑
   依赖：vendor/ 下的 Vue、Element Plus、图标包（在 ui-prototype.html 末尾按顺序引入）
   组成：
   - D        示例数据。响应式，原型里的筛选、勾选、开关直接读写它
   - PARTS    可复用组件（后台外壳等），模板写在文档的 <script type="text/x-template"> 里
   - SCREENS  每张原型图对应的根组件，正文里用 data-proto 指定
   改原型 = 改文档里的模板 + 改这里的示例数据，不需要构建
   ============================================================ */
(function () {
  'use strict';

  var Vue = window.Vue, EP = window.ElementPlus, Icons = window.ElementPlusIconsVue;
  if (!Vue || !EP || !Icons) {
    console.error('[proto] vendor/ 下的 Vue 或 Element Plus 没有加载，原型无法渲染');
    return;
  }

  var reactive = Vue.reactive;
  var ElMessage = EP.ElMessage, ElMessageBox = EP.ElMessageBox;

  /* Element Plus 的发行文件不带语言包，这里内置简体中文（组件内置文案：分页、空数据等） */
  var zhCn = {
    name: 'zh-cn',
    el: {
      datepicker: {
        now: '此刻', today: '今天', cancel: '取消', clear: '清空', confirm: '确定',
        selectDate: '选择日期', selectTime: '选择时间', startDate: '开始日期', startTime: '开始时间',
        endDate: '结束日期', endTime: '结束时间', prevYear: '前一年', nextYear: '后一年', prevMonth: '上个月', nextMonth: '下个月',
        year: '年', month1: '1 月', month2: '2 月', month3: '3 月', month4: '4 月', month5: '5 月', month6: '6 月',
        month7: '7 月', month8: '8 月', month9: '9 月', month10: '10 月', month11: '11 月', month12: '12 月',
        weeks: { sun: '日', mon: '一', tue: '二', wed: '三', thu: '四', fri: '五', sat: '六' },
        months: { jan: '一月', feb: '二月', mar: '三月', apr: '四月', may: '五月', jun: '六月', jul: '七月', aug: '八月', sep: '九月', oct: '十月', nov: '十一月', dec: '十二月' }
      },
      select: { loading: '加载中', noMatch: '无匹配数据', noData: '无数据', placeholder: '请选择' },
      pagination: { goto: '前往', pagesize: '条/页', total: '共 {total} 条', pageClassifier: '页', page: '页', prev: '上一页', next: '下一页', currentPage: '第 {pager} 页' },
      dialog: { close: '关闭此对话框' },
      drawer: { close: '关闭此对话框' },
      table: { emptyText: '暂无数据' },
      tree: { emptyText: '暂无数据' },
      popconfirm: { confirmButtonText: '确定', cancelButtonText: '取消' }
    }
  };
  var enUs = {
    name: 'en',
    el: {
      datepicker: {
        now: 'Now', today: 'Today', cancel: 'Cancel', clear: 'Clear', confirm: 'OK',
        selectDate: 'Select date', selectTime: 'Select time', startDate: 'Start Date', startTime: 'Start Time',
        endDate: 'End Date', endTime: 'End Time', prevYear: 'Previous Year', nextYear: 'Next Year', prevMonth: 'Previous Month', nextMonth: 'Next Month',
        year: '', month1: 'January', month2: 'February', month3: 'March', month4: 'April', month5: 'May', month6: 'June',
        month7: 'July', month8: 'August', month9: 'September', month10: 'October', month11: 'November', month12: 'December',
        weeks: { sun: 'Sun', mon: 'Mon', tue: 'Tue', wed: 'Wed', thu: 'Thu', fri: 'Fri', sat: 'Sat' },
        months: { jan: 'Jan', feb: 'Feb', mar: 'Mar', apr: 'Apr', may: 'May', jun: 'Jun', jul: 'Jul', aug: 'Aug', sep: 'Sep', oct: 'Oct', nov: 'Nov', dec: 'Dec' }
      },
      select: { loading: 'Loading', noMatch: 'No matching data', noData: 'No data', placeholder: 'Select' },
      pagination: { goto: 'Go to', pagesize: '/page', total: 'Total {total}', pageClassifier: '', page: '', prev: 'Go to previous page', next: 'Go to next page', currentPage: 'page {pager}' },
      dialog: { close: 'Close this dialog' },
      drawer: { close: 'Close this dialog' },
      table: { emptyText: 'No Data' },
      tree: { emptyText: 'No Data' },
      popconfirm: { confirmButtonText: 'Yes', cancelButtonText: 'No' }
    }
  };

  /* ---------- 语言切换 ----------
     模板只写中文；英文放在 EN 词典里（键是中文原文），EN_RULES 处理带数字的句子。
     切到英文：遍历原型里的文本节点与 placeholder / title 属性，把中文换成英文，并记下原文；
     之后 Vue 新渲染出来的内容（抽屉、下拉、提示）由 MutationObserver 接着处理。
     切回中文：按记下的原文还原。真实项目用 vue-i18n（见前端工程结构），
     这里这样做只是为了让原型不改模板就能演示中英文切换。 */
  var LANG_KEY = 'uamp-proto-lang';
  var LANG = reactive({ now: storedLang() });
  var EN = {
    '工作台': 'Dashboard',
    '应用管理': 'Applications',
    '应用列表': 'App List',
    '应用分组': 'App Groups',
    '应用菜单管理': 'Portal Menu',
    '授权管理': 'Authorization',
    '授权码管理': 'Authorization Codes',
    '授权权限分配': 'Permissions',
    '授权使用记录': 'Verification Logs',
    '代理管理': 'Proxy',
    '代理规则管理': 'Proxy Rules',
    'Nginx 配置管理': 'Nginx Config',
    '配置发布记录': 'Publish History',
    '配置历史版本': 'Config Versions',
    '运行监控': 'Monitoring',
    '应用健康检查': 'Health Checks',
    'Nginx 服务状态': 'Nginx Status',
    '访问日志': 'Access Logs',
    '系统管理': 'System',
    '管理员管理': 'Administrators',
    '角色权限': 'Roles',
    '系统参数': 'Settings',
    '操作日志': 'Audit Logs',
    '管理后台': 'Admin Console',
    '超级管理员': 'Super Admin',
    '个人信息': 'Profile',
    '修改密码': 'Change Password',
    '退出登录': 'Sign Out',
    '退出': 'Sign Out',
    'Nginx 运行中': 'Nginx running',
    '搜索': 'Search',
    '重置': 'Reset',
    '取消': 'Cancel',
    '确定': 'OK',
    '保存': 'Save',
    '删除': 'Delete',
    '编辑': 'Edit',
    '查看': 'View',
    '对比': 'Compare',
    '回滚': 'Roll Back',
    '回滚…': 'Roll Back…',
    '重载': 'Reload',
    '更多': 'More',
    '新增': 'Added',
    '新增应用': 'Add Application',
    '复制': 'Copy',
    '复制全部': 'Copy All',
    '生成': 'Generate',
    '共': 'Total',
    '个': '',
    '不限': 'Unlimited',
    '使用/上限': 'Used/Max',
    '在线/并发': 'Online/Max',
    '在线': 'Online',
    '正常': 'Normal',
    '异常': 'Unhealthy',
    '未检测': 'Not Checked',
    '已发布': 'Published',
    '待发布': 'Pending',
    '已禁用': 'Disabled',
    '未启用': 'Disabled',
    '已启用': 'Enabled',
    '已停用': 'Disabled',
    '启用': 'Enable',
    '禁用': 'Disable',
    '停用': 'Disable',
    '是否启用': 'Enabled',
    '启用状态': 'Status',
    '全部分组': 'All Groups',
    '全部状态': 'All Statuses',
    '从未': 'Never',
    '已过期': 'Expired',
    '待启用': 'Inactive',
    '一个授权码，进入全部已授权应用': 'One code, all your authorized apps',
    '验证通过后打开应用门户。会话持续使用会自动续期，期间对每个应用的访问都会被记录。': 'After verification you enter the app portal. Your session renews automatically while in use, and access to every app is logged.',
    'UAMP 统一应用管理平台': 'UAMP Platform',
    '应用门户': 'App Portal',
    '授权验证': 'Enter Authorization Code',
    '请输入管理员发给你的授权码': 'Enter the authorization code you received from the administrator',
    '进入应用门户': 'Enter App Portal',
    '授权码已过期，请联系管理员延期': 'This code has expired. Ask the administrator to extend it',
    '没有授权码？请联系平台管理员获取': 'No code? Ask the platform administrator',
    '一次验证': 'Verify once',
    '不用逐个记每个应用的账号': 'No need to remember an account for each app',
    '按需授权': 'Authorized as needed',
    '只看得到被授权的应用': 'Only see the apps you are authorized for',
    '全程留痕': 'Fully audited',
    '每次访问都有记录可查': 'Every access is on record',
    '仅限授权用户访问': 'Authorized users only',
    '© 2026 UAMP 统一应用管理平台': '© 2026 UAMP · Unified Application Management Platform',
    '© 2026 UAMP 统一应用管理平台 · 仅限授权用户访问': '© 2026 UAMP · Unified Application Management Platform · Authorized users only',
    '辽ICP备2026003691号-2': 'ICP License 辽ICP备2026003691号-2',
    '会话信息': 'Session',
    '合': 'P',
    '只显示已授权的应用': 'Only authorized apps are shown',
    '剩余': 'Time left',
    '进入应用': 'Open',
    '登录时间': 'Logged in at',
    '会话时长': 'Session',
    '剩余时间': 'Time left',
    '来源 IP': 'Source IP',
    '设备': 'Device',
    '可访问应用': 'Accessible apps',
    '持续使用会自动续期，不需要手动操作': 'Renews automatically while in use, no action needed',
    '退出后需要重新输入授权码才能进入，确定退出吗？': 'You will need to enter the authorization code again to get in. Sign out now?',
    '应用接入、授权签发、代理配置，一处管好': 'App onboarding, authorization and proxy config, all in one place',
    '管理后台负责应用接入、授权码发放与 Nginx 配置发布；所有变更留痕，可随时回滚。': 'The admin console handles app onboarding, authorization codes and Nginx config publishing. Every change is tracked and can be rolled back.',
    'UAMP 管理后台': 'UAMP Admin Console',
    '管理员入口': 'Admin sign-in',
    '管理员登录': 'Admin Sign-in',
    '使用管理员账号登录': 'Sign in with an administrator account',
    '用户名': 'Username',
    '密码': 'Password',
    '登录': 'Sign In',
    '应用接入': 'App Onboarding',
    '填目标地址即可上线，配置自动生成': 'Enter a target address and go live; config is generated for you',
    '授权签发': 'Authorization',
    '授权码只存摘要，随时延期或作废': 'Codes are stored as hashes only; extend or revoke anytime',
    '安全发布': 'Safe Publishing',
    '校验、备份、发布、回滚一步不落': 'Validate, back up, publish and roll back, every step',
    '名称 / 编码 / 访问路径': 'Name / Code / Path',
    '应用': 'App',
    '访问路径': 'Access Path',
    '分组': 'Group',
    '健康状态': 'Health',
    '配置状态': 'Config',
    '操作': 'Actions',
    '名称': 'Name',
    '代理配置': 'Proxy Config',
    '检查': 'Check',
    '立即检查': 'Check Now',
    '基本信息': 'Basic Info',
    '应用名称': 'App Name',
    '例如：数据管理系统': 'e.g. Data Management System',
    '应用编码': 'App Code',
    '唯一，创建后不可修改': 'Unique, cannot be changed after creation',
    '所属分组': 'Group',
    '图标 / 描述': 'Icon / Desc.',
    '一句话描述': 'One-line description',
    '接入配置（主代理规则）': 'Access Config (Primary Proxy Rule)',
    '格式正确，与现有规则无冲突': 'Valid, no conflict with existing rules',
    '目标服务': 'Target',
    '转发模式': 'Forwarding',
    '剥离前缀': 'Strip Prefix',
    '保留前缀': 'Keep Prefix',
    '剥离前缀：': 'Strip prefix: ',
    '，应用部署在根路径时使用': ', for apps deployed at the root path',
    '保留前缀：': 'Keep prefix: ',
    '，应用部署在子路径时使用': ', for apps deployed under a sub-path',
    '应用使用 WebSocket 时开启': 'Enable when the app uses WebSocket',
    '预检未通过：目标服务连接被拒绝': 'Pre-check failed: target refused the connection',
    '应用可能尚未启动。可以保存，建议确认后再发布配置。': 'The app may not be running yet. You can save it, but confirm before publishing the config.',
    '已保存：应用已创建，主代理规则待发布': 'Saved. App created; primary proxy rule pending publish',
    '搜索应用': 'Search apps',
    '平台概览': 'Overview',
    '实时': 'Live',
    '应用总数': 'Total Apps',
    '启用中': 'Enabled',
    '异常应用': 'Unhealthy Apps',
    '需处理': 'Needs attention',
    '正常授权码': 'Active Codes',
    '7 天内过期': 'Expiring in 7 days',
    '授权码': 'Code',
    '全部授权码': 'All codes',
    'Nginx 运行状态': 'Nginx Status',
    '运行中': 'Running',
    '版本': 'Version',
    '当前生效版本': 'Live Version',
    '最近发布': 'Last Publish',
    '发布人': 'Published By',
    '去处理': 'Review',
    '授权码构成': 'Codes by Status',
    '快捷操作': 'Quick Actions',
    '发布配置': 'Publish Config',
    '应用运行状态': 'App Status',
    '只显示启用中的应用，异常排在最前': 'Enabled apps only, unhealthy first',
    '查看全部': 'View All',
    '响应耗时': 'Latency',
    '最近检查': 'Last Checked',
    '名称 / 授权码前缀': 'Name / Code Prefix',
    '搜索授权码': 'Search codes',
    '状态': 'Status',
    '有效期至': 'Valid Until',
    '权限': 'Apps',
    '延期': 'Extend',
    '提前失效': 'Expire Now',
    '重新签发': 'Reissue',
    '强制下线': 'Force Sign-out',
    '自定义': 'Custom',
    '永久有效': 'Never expires',
    '生成授权码': 'Generate Codes',
    '生成方式': 'Mode',
    '系统生成': 'System-generated',
    '生成后在结果窗口复制并妥善保存，明文只展示这一次': 'Copy the codes from the result window and keep them safe; the plaintext is shown only once',
    '便于识别发放对象': 'Identifies the recipient',
    '由系统随机产生，适合对外发放': 'Random code generated by the system; best for external users',
    '按内部约定自己指定，便于记忆': 'Define your own code; easier to remember',
    '前缀': 'Prefix',
    '数量': 'Count',
    '一次最多 100 个，共用下面的设置': 'Up to 100 at a time, sharing the settings below',
    '8–32 位字母与数字，如 TEAM2026': '8–32 letters and digits, e.g. TEAM2026',
    '8–32 位，只能包含字母与数字，并且至少各有一个': '8–32 characters: letters and digits only, at least one of each',
    '只能包含字母与数字': 'Letters and digits only',
    '需要至少包含一个字母': 'Needs at least one letter',
    '需要至少包含一个数字': 'Needs at least one digit',
    '同一字符不能连续出现 4 次': 'No character may repeat 4 times in a row',
    '不能包含连续递增或递减的 4 位，如 1234、ABCD': 'No 4 consecutive ascending or descending characters, e.g. 1234, ABCD',
    '自定义…': 'Custom…',
    '小时': 'hours',
    '用它登录后持续使用会自动续期，超过时长没有任何操作才需要重新验证': 'A session started with this code renews automatically while in use; re-verification is needed only after this long without any activity',
    '并发上限': 'Max Online',
    '同时在线的会话数，0 = 不限': 'Sessions online at the same time; 0 = unlimited',
    '授权码已生成': 'Codes Generated',
    '明文': 'The plaintext ',
    '仅展示这一次': 'is shown only once',
    '，关闭后无法再次查看；如遗失，请在列表中使用"重新签发"。': '; it cannot be viewed again after closing. If lost, use "Reissue" in the list.',
    '我已妥善保存': 'I Have Saved It',
    '重新生成': 'Regenerate',
    '授权码已复制': 'Code copied',
    '已复制全部授权码': 'All codes copied',
    '复制失败，请手动选择复制': 'Copy failed. Please select and copy manually',
    '已重新生成，刚才那一批已作废': 'Regenerated. The previous batch is now void',
    '按授权码': 'By Code',
    '按应用': 'By App',
    '左侧选授权码，右侧勾选可访问的应用': 'Pick a code on the left, then tick the apps it may access',
    '左侧选应用，右侧勾选可使用它的授权码': 'Pick an app on the left, then tick the codes that may use it',
    '保存后立即影响': 'Takes effect immediately for ',
    '个在线会话': 'online session(s)',
    '已停用，不可勾选': 'Disabled, cannot be selected',
    'Nginx 服务': 'Nginx',
    '待发布变更': 'Pending Changes',
    '新增 1 · 修改 1': '1 added · 1 modified',
    '上次校验': 'Last Validation',
    '通过': 'Passed',
    'Agent 连接': 'Agent',
    '响应 4 ms': '4 ms response',
    '预览配置': 'Preview Config',
    '校验': 'Validate',
    '发布': 'Publish',
    '查看错误日志': 'View Error Log',
    '配置预览': 'Config Preview',
    '发布记录': 'Publish History',
    '历史版本': 'Versions',
    '将要发布的片段 · 34 条规则': 'Fragment to publish · 34 rules',
    '与线上不一致：2 处': '2 differences from live',
    '本次变更清单': 'Changes in This Publish',
    '修改': 'Modified',
    '无冲突': 'No Conflicts',
    '规则无冲突，目标地址均在允许网段内': 'No rule conflicts; all targets are within allowed networks',
    '读取超时 60s → 120s': 'Read timeout 60s → 120s',
    '说明': 'Details',
    '时间': 'Time',
    '规则数': 'Rules',
    '发布时间': 'Published At',
    '操作人': 'Operator',
    '触发方式': 'Trigger',
    '手动': 'Manual',
    '校验结果': 'Validation',
    '失败': 'Failed',
    '发布结果': 'Result',
    '未发布': 'Not Published',
    '成功': 'Succeeded',
    '已回滚': 'Rolled Back',
    '耗时': 'Duration',
    '可回滚': 'Can Roll Back',
    '当前生效': 'Live',
    '发布后健康检查失败，自动回滚到 v21': 'Post-publish health check failed, rolled back to v21',
    '将执行：预览 → 校验 → 发布 → 验证': 'Runs: preview → validate → publish → verify',
    '我已知悉变更内容，发布后立即生效': 'I have reviewed the changes; publishing takes effect immediately',
    '确认发布': 'Confirm Publish',
    '预览': 'Preview',
    '验证': 'Verify',
    '原型示意：校验 → 发布 → 验证，完成后以通知报告结果': 'Prototype demo: validate → publish → verify, then report the result as a notification',
    '数据管理系统': 'Data Management System',
    '数据分析系统': 'Data Analysis System',
    '任务管理系统': 'Task Management System',
    '质量追溯系统': 'Quality Tracing System',
    '设备台账': 'Equipment Ledger',
    '旧报表系统': 'Legacy Reports',
    '历史报表查询（已停用）': 'Legacy report queries (disabled)',
    '业务数据的录入、查询与维护': 'Enter, query and maintain business data',
    '多维报表与可视化分析': 'Multi-dimensional reports and visual analysis',
    '任务的创建、派发与进度跟踪': 'Create, dispatch and track tasks',
    '批次质量数据追溯与预警': 'Batch quality tracing and alerts',
    '设备档案、维保与点检记录': 'Equipment records, maintenance and inspections',
    '数据管理': 'Data',
    '业务管理': 'Business',
    '其他应用': 'Other',
    '合作伙伴-A': 'Partner-A',
    '合作伙伴-C': 'Partner-C',
    '合作伙伴-D': 'Partner-D',
    '合作方-B': 'Partner-B',
    '合作方-E': 'Partner-E',
    '华东项目组': 'East China Team',
    '临时-测试': 'Temp-Test',
    '西南办事处': 'Southwest Office',
    '供应商-甲': 'Vendor-A',
    '供应商-乙': 'Vendor-B',
    '审计-外部': 'Audit-External',
    '测试-联调': 'Test-Integration',
    '运维-值班': 'Ops On Call',
    /* 手机布局 */
    '菜单': 'Menu',
    '管理员菜单': 'Admin menu',
    '打开会话信息': 'Open session info',
    '关闭': 'Close',
    '语言': 'Language',
    '辽公网安备21021102002074号': 'Public Security Record 辽公网安备21021102002074号',
  };
  /* 工作台日期里的星期 */
  var WEEKDAY = { '星期一': 'Monday', '星期二': 'Tuesday', '星期三': 'Wednesday', '星期四': 'Thursday', '星期五': 'Friday', '星期六': 'Saturday', '星期日': 'Sunday', '星期天': 'Sunday' };
  var EN_RULES = [
    /* 时长与相对时间 */
    [/^(\d+) 天 (\d+) 小时$/, function (m, d, h) { return d + ' days ' + h + ' hours'; }],
    [/^(\d+) 天$/, function (m, n) { return n + (n === '1' ? ' day' : ' days'); }],
    [/^(\d+) 小时$/, function (m, n) { return n + (n === '1' ? ' hour' : ' hours'); }],
    [/^(\d+) 分钟$/, function (m, n) { return n + ' min'; }],
    [/^(\d+) 分钟前$/, function (m, n) { return n + ' min ago'; }],
    /* 计数："共 13 个""3 个应用""启用 5""正常（9）" */
    [/^共 (\d+) 个$/, function (m, n) { return 'Total ' + n; }],
    [/^(\d+) 个应用$/, function (m, n) { return n + (n === '1' ? ' app' : ' apps'); }],
    [/^(\d+) 个授权码，共用同一套设置$/, function (m, n) { return n + ' codes sharing the same settings'; }],
    [/^本次生成 (\d+) 个$/, function (m, n) { return n + ' generated'; }],
    [/^已选 (\d+) 个$/, function (m, n) { return n + ' selected'; }],
    [/^(\d+) \/ 不限$/, function (m, n) { return n + ' / Unlimited'; }],
    [/^(\d+) 条待发布$/, function (m, n) { return n + ' pending'; }],
    [/^(\d+) 条$/, function (m, n) { return n + ' items'; }],
    [/^(正常|7 天内过期|已过期|待启用) (\d+)$/, function (m, a, n) { return tr(a) + ' ' + n; }],
    [/^(正常|已过期|待启用)（(\d+)）$/, function (m, a, n) { return tr(a) + ' (' + n + ')'; }],
    [/^(启用|停用) (\d+)$/, function (m, a, n) { return n + ' ' + (a === '启用' ? 'enabled' : 'disabled'); }],
    [/^(\d+) 个（(.+?) (\d+) · (.+?) (\d+)）$/, function (m, n, a, x, b, y) { return n + ' (' + tr(a) + ' ' + x + ' · ' + tr(b) + ' ' + y + ')'; }],
    [/^(\d+) 条待发布变更（新增 (\d+) · 修改 (\d+)）$/, function (m, n, a, b) { return n + ' pending changes (' + a + ' added · ' + b + ' modified)'; }],
    [/^(\d+) 分钟前 · (\d+) 条规则$/, function (m, a, b) { return a + ' min ago · ' + b + ' rules'; }],
    [/^当前生效 (v\d+) · (\d+) 条待发布$/, function (m, v, n) { return v + ' live · ' + n + ' pending'; }],
    [/^([\d.]+) · 已运行 (\d+) 天$/, function (m, v, n) { return v + ' · up ' + n + ' days'; }],
    [/^(.+?) (星期[一二三四五六日天]) · 数据每 (\d+) 秒刷新$/, function (m, d, w, n) { return d + ' ' + WEEKDAY[w] + ' · refreshes every ' + n + ' s'; }],
    /* 门户 */
    [/^你好，(.+)$/, function (m, n) { return 'Hello, ' + tr(n); }],
    [/^当前授权码可访问 (\d+) 个应用 · (.+)$/, function (m, n, rest) { return 'This code can access ' + n + ' apps · ' + tr(rest); }],
    [/^会话时长 (.+)$/, function (m, d) { return 'session ' + tr(d); }],
    [/^(.+)，持续使用会自动续期$/, function (m, d) { return tr(d) + ', renews automatically while in use'; }],
    [/^剩余 (.+)$/, function (m, d) { return tr(d) + ' left'; }],
    [/^(.+)　可访问的应用$/, function (m, n) { return 'Apps accessible to ' + tr(n); }],
    [/^(.+)　已授权的授权码$/, function (m, n) { return 'Codes authorized for ' + tr(n); }],
    [/^(\d+) 天（管理员为该授权码设置）$/, function (m, n) { return n + ' days (set by the administrator for this code)'; }],
    /* 授权码 */
    [/^长度需要在 8–32 位之间，目前 (\d+) 位$/, function (m, n) { return 'Length must be 8–32 characters, now ' + n; }],
    [/^符合规则，保存为 (.+)$/, function (m, c) { return 'Looks good; it will be saved as ' + c; }],
    [/^重新生成会作废刚生成的这 (\d+) 个授权码（它们还没有分发出去），并按相同的设置再生成一批。$/,
      function (m, n) { return 'Regenerating voids the ' + n + ' codes just generated (not distributed yet) and creates a new batch with the same settings.'; }],
    [/^有效期　至 (.+)$/, function (m, d) { return 'Valid until ' + d; }],
    [/^已保存：授权已更新，(\d+) 个在线会话下次请求即按新权限判断$/,
      function (m, n) { return 'Saved. Authorization updated; ' + n + ' online session(s) will use the new permissions on the next request'; }],
    /* 登录 */
    [/^账号已锁定，请 (\d+) 分钟后重试$/, function (m, n) { return 'Account locked. Try again in ' + n + ' min'; }],
    [/^用户名或密码错误，还可尝试 (\d+) 次$/, function (m, n) { return 'Wrong username or password. ' + n + ' attempts left'; }],
    [/^连续输错 (\d+) 次将锁定 (\d+) 分钟$/, function (m, a, b) { return a + ' consecutive failures lock the account for ' + b + ' min'; }],
    /* 其它：带文件名行号的错误、"应用 → 目标" */
    [/^(.+) 第 (\d+) 行：(.+)$/, function (m, f, n, msg) { return f + ' line ' + n + ': ' + msg; }],
    [/^(.+) → (.+)$/, function (m, a, b) { return tr(a) + ' → ' + b; }]
  ];
  var I18N_SKIP = '.lang-switch, .proto-url, .code-view pre, [data-i18n-skip]';   // 这些里面不翻译：语言开关本身、地址栏、Nginx 配置正文
  var I18N_SCOPE = '.proto, .el-popper, .el-message, .el-message-box, .el-overlay';
  var I18N_ATTRS = ['placeholder', 'title', 'aria-label', 'alt'];
  var ORIG_TEXT = new Map(), ORIG_ATTR = new Map();

  function storedLang() { try { return localStorage.getItem(LANG_KEY) === 'en' ? 'en' : 'zh'; } catch (e) { return 'zh'; } }
  function hasZh(s) { return /[\u4e00-\u9fff]/.test(s); }
  function tr(src) {
    var s = src.trim();
    if (!s || !hasZh(s)) return null;
    if (Object.prototype.hasOwnProperty.call(EN, s)) return EN[s];
    for (var i = 0; i < EN_RULES.length; i++) {
      var m = s.match(EN_RULES[i][0]);
      if (m) return EN_RULES[i][1].apply(null, m);
    }
    return null;
  }
  function inScope(node) {
    var el = node.nodeType === 3 ? node.parentElement : node;
    return !!(el && el.closest && !el.closest(I18N_SKIP) && el.closest(I18N_SCOPE));
  }
  function translateText(node) {
    if (!inScope(node)) return;
    var src = node.nodeValue, core = src.trim(), out = tr(src);
    if (out == null) return;
    ORIG_TEXT.set(node, src);
    /* "名称　值" 这种"标签 + 全角空格 + 值"的写法，英文里标签后面补一个冒号 */
    var labelled = /\u3000$/.test(src);
    node.nodeValue = src.replace(core, out + (labelled ? ':' : '')).replace(/\u3000/g, ' ');
  }
  function translateAttrs(el) {
    I18N_ATTRS.forEach(function (a) {
      var v = el.getAttribute(a);
      if (!v) return;
      var out = tr(v);
      if (out == null) return;
      if (!ORIG_ATTR.has(el)) ORIG_ATTR.set(el, {});
      ORIG_ATTR.get(el)[a] = v;
      el.setAttribute(a, v.replace(v.trim(), out));
    });
  }
  function walk(root) {
    if (!root) return;
    if (root.nodeType === 3) { translateText(root); return; }
    translateAttrs(root);
    if (root.querySelectorAll) root.querySelectorAll('*').forEach(translateAttrs);   /* 输入框的 placeholder、弹层的 title 等 */
    var tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT), node;
    while ((node = tw.nextNode())) translateText(node);
  }
  /* 表单输入框里预填的示例内容（应用名称、授权码名称）：输入框的值不是文本节点，切换语言时要跟着变 */
  function sampleText(zh) { return LANG.now === 'en' ? (tr(zh) || zh) : zh; }
  function i18nRoots() {
    return Array.prototype.slice.call(document.querySelectorAll('.proto')).concat(
      Array.prototype.slice.call(document.querySelectorAll('.el-popper, .el-message, .el-message-box, .el-overlay')));
  }
  function setLang(lang) {
    if (lang !== 'en' && lang !== 'zh') return;
    LANG.now = lang;
    try { localStorage.setItem(LANG_KEY, lang); } catch (e) { /* 隐私模式下忽略 */ }
    document.querySelectorAll('.proto').forEach(function (el) {
      el.setAttribute('lang', lang === 'en' ? 'en' : 'zh-CN');
      el.setAttribute('data-lang', lang);
    });
    if (lang === 'en') {
      i18nRoots().forEach(walk);
    } else {
      ORIG_TEXT.forEach(function (src, node) { node.nodeValue = src; });
      ORIG_ATTR.forEach(function (attrs, el) { Object.keys(attrs).forEach(function (a) { el.setAttribute(a, attrs[a]); }); });
      ORIG_TEXT.clear(); ORIG_ATTR.clear();
    }
  }
  var langObserver = new MutationObserver(function (list) {
    if (LANG.now !== 'en') return;
    list.forEach(function (m) {
      if (m.type === 'characterData') translateText(m.target);
      else if (m.type === 'attributes') translateAttrs(m.target);
      else m.addedNodes.forEach(function (n) { if (n.nodeType === 3) translateText(n); else if (n.nodeType === 1) walk(n); });
    });
  });

  /* ---------- 文案映射 ---------- */
  var STATUS_TEXT = { ok: '正常', soon: '7 天内过期', bad: '已过期', mute: '待启用' };
  var HEALTH_TEXT = { ok: '正常', bad: '异常', none: '未检测' };
  var CFG_TEXT = { published: '已发布', pending: '待发布', off: '未启用' };

  /* ---------- 示例数据 ---------- */
  var D = reactive({
    apps: [
      { id: 1, name: '数据管理系统', code: 'DATA_SYS', path: '/data', group: '数据管理', tone: 'indigo', icon: 'DataBoard',
        health: 'ok', enabled: true, cfg: 'pending', latency: '12 ms', latPct: 14, checked: '1 分钟前',
        desc: '业务数据的录入、查询与维护', target: 'http://10.0.0.11:8081' },
      { id: 2, name: '数据分析系统', code: 'ANALYSIS_SYS', path: '/analysis', group: '数据管理', tone: 'cyan', icon: 'Histogram',
        health: 'bad', enabled: true, cfg: 'published', latency: '', latPct: 0, checked: '1 分钟前',
        desc: '多维报表与可视化分析', target: 'http://10.0.0.12:8082' },
      { id: 3, name: '任务管理系统', code: 'TASK_SYS', path: '/task', group: '业务管理', tone: 'amber', icon: 'Tickets',
        health: 'ok', enabled: true, cfg: 'pending', latency: '35 ms', latPct: 38, checked: '1 分钟前',
        desc: '任务的创建、派发与进度跟踪', target: 'http://10.0.0.13:8083' },
      { id: 4, name: '质量追溯系统', code: 'TRACE_SYS', path: '/trace', group: '业务管理', tone: 'green', icon: 'Finished',
        health: 'ok', enabled: true, cfg: 'published', latency: '21 ms', latPct: 24, checked: '2 分钟前',
        desc: '批次质量数据追溯与预警', target: 'http://10.0.0.14:8084' },
      { id: 5, name: '设备台账', code: 'DEVICE_SYS', path: '/device', group: '其他应用', tone: 'violet', icon: 'Cpu',
        health: 'ok', enabled: true, cfg: 'published', latency: '18 ms', latPct: 20, checked: '2 分钟前',
        desc: '设备档案、维保与点检记录', target: 'http://10.0.0.15:8085' },
      { id: 6, name: '旧报表系统', code: 'REPORT_SYS', path: '/report', group: '其他应用', tone: 'slate', icon: 'Document',
        health: 'none', enabled: false, cfg: 'off', latency: '', latPct: 0, checked: '从未',
        desc: '历史报表查询（已停用）', target: 'http://10.0.0.16:8086' }
    ],
    /* 门户：合作伙伴-A 的可见应用，按分组 */
    portalUser: '合作伙伴-A',
    portalGroups: [
      { name: '数据管理', tone: 'cyan', ids: [1, 2] },
      { name: '业务管理', tone: 'amber', ids: [3] }
    ],
    portalMark: '数据管理系统',

    /* 授权码：正常 9（其中 7 天内过期 2）、已过期 3、待启用 1 */
    codes: [
      { id: 1, name: '合作伙伴-A', mask: 'ABCD-****', status: 'ok', valid: '2026-12-25', used: 3, limit: 0, online: 1, concurrent: 5 , duration: '7 天' },
      { id: 2, name: '合作伙伴-C', mask: 'CDEF-****', status: 'ok', valid: '2027-06-30', used: 12, limit: 0, online: 2, concurrent: 10 , duration: '7 天' },
      { id: 3, name: '华东项目组', mask: 'GHJK-****', status: 'soon', valid: '2026-11-30', used: 27, limit: 0, online: 3, concurrent: 0 , duration: '2 小时' },
      { id: 4, name: '临时-测试', mask: 'IJKL-****', status: 'mute', valid: '永久有效', used: 0, limit: 10, online: 0, concurrent: 0 , duration: '12 小时', custom: true },
      { id: 5, name: '合作方-B', mask: 'EFGH-****', status: 'bad', valid: '2026-11-01', used: 8, limit: 0, online: 0, concurrent: 0 , duration: '7 天' },
      { id: 6, name: '西南办事处', mask: 'LMNP-****', status: 'soon', valid: '2026-12-01', used: 19, limit: 0, online: 1, concurrent: 5 , duration: '1 天' },
      { id: 7, name: '供应商-甲', mask: 'QRST-****', status: 'ok', valid: '2027-03-31', used: 6, limit: 0, online: 0, concurrent: 5 , duration: '30 天' },
      { id: 8, name: '供应商-乙', mask: 'UVWX-****', status: 'bad', valid: '2026-10-15', used: 22, limit: 0, online: 0, concurrent: 5 , duration: '7 天' },
      { id: 9, name: '审计-外部', mask: 'YZAB-****', status: 'bad', valid: '2026-09-30', used: 4, limit: 20, online: 0, concurrent: 1 , duration: '2 小时' },
      { id: 10, name: '合作伙伴-D', mask: 'CDEF-****', status: 'ok', valid: '2027-01-31', used: 9, limit: 0, online: 1, concurrent: 5 , duration: '7 天' },
      { id: 11, name: '测试-联调', mask: 'MNOP-****', status: 'ok', valid: '2026-12-31', used: 41, limit: 100, online: 0, concurrent: 3 , duration: '12 小时', custom: true },
      { id: 12, name: '合作方-E', mask: 'QRST-****', status: 'ok', valid: '永久有效', used: 15, limit: 0, online: 1, concurrent: 0 , duration: '30 天' },
      { id: 13, name: '运维-值班', mask: 'VWXY-****', status: 'ok', valid: '2027-06-30', used: 7, limit: 0, online: 2, concurrent: 10 , duration: '8 小时' }
    ],

    /* 授权权限分配：右侧的应用树（按授权码）与授权码树（按应用） */
    treeApps: [
      { id: 'g1', label: '数据管理', tone: 'cyan', icon: 'Grid', children: [
        { id: 'a1', label: '数据管理系统', meta: '/data', tone: 'indigo', icon: 'DataBoard' },
        { id: 'a2', label: '数据分析系统', meta: '/analysis', tone: 'cyan', icon: 'Histogram' }
      ] },
      { id: 'g2', label: '业务管理', tone: 'amber', icon: 'Tickets', children: [
        { id: 'a3', label: '任务管理系统', meta: '/task', tone: 'amber', icon: 'Tickets' },
        { id: 'a4', label: '质量追溯系统', meta: '/trace', tone: 'green', icon: 'Finished' }
      ] },
      { id: 'g3', label: '其他应用', tone: 'violet', icon: 'Cpu', children: [
        { id: 'a5', label: '设备台账', meta: '/device', tone: 'violet', icon: 'Cpu' },
        { id: 'a6', label: '旧报表系统', meta: '/report', tone: 'slate', icon: 'Document', disabled: true, hint: '已停用，不可勾选' }
      ] }
    ],
    treeCodes: [
      { id: 's1', label: '正常（9）', children: [
        { id: 'c1', label: '合作伙伴-A', meta: 'ABCD-****' },
        { id: 'c2', label: '合作伙伴-C', meta: 'CDEF-****' },
        { id: 'c3', label: '华东项目组', meta: 'GHJK-****' },
        { id: 'c7', label: '供应商-甲', meta: 'QRST-****' }
      ] },
      { id: 's2', label: '已过期（3）', children: [
        { id: 'c5', label: '合作方-B', meta: 'EFGH-****' },
        { id: 'c8', label: '供应商-乙', meta: 'UVWX-****' }
      ] },
      { id: 's3', label: '待启用（1）', children: [
        { id: 'c4', label: '临时-测试', meta: 'IJKL-****' }
      ] }
    ],
    checkedApps: ['a1', 'a2'],
    checkedCodes: ['c1', 'c2'],

    /* Nginx 配置管理：发布记录与历史版本 */
    publishLogs: [
      { time: '2026-11-25 20:00:12', ver: 'v23', way: '手动', by: 'admin', check: '通过', result: '成功', cost: '1.8 s', rolled: '—' },
      { time: '2026-11-25 19:41:03', ver: 'v22', way: '手动', by: 'admin', check: '失败', result: '未发布', cost: '—', rolled: 'uamp.conf 第 118 行：unknown directive "proxy_add_x_forwarded_forr"' },
      { time: '2026-11-24 16:20:45', ver: 'v22', way: '手动', by: 'admin', check: '通过', result: '已回滚', cost: '2.1 s', rolled: '发布后健康检查失败，自动回滚到 v21' },
      { time: '2026-11-22 10:05:30', ver: 'v21', way: '手动', by: 'admin', check: '通过', result: '成功', cost: '1.6 s', rolled: '—' }
    ],
    versions: [
      { ver: 'v23', rules: 34, time: '2026-11-25 20:00:12', by: 'admin', current: true },
      { ver: 'v22', rules: 33, time: '2026-11-24 16:20:45', by: 'admin', current: false },
      { ver: 'v21', rules: 33, time: '2026-11-22 10:05:30', by: 'admin', current: false },
      { ver: 'v20', rules: 31, time: '2026-11-15 09:42:18', by: 'admin', current: false }
    ]
  });

  /* ---------- 授权码：规范化、自定义校验、会话时长的显示（规则与设计文档一致） ---------- */
  var CODE_ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ';   /* 32 个字符，去掉易混淆的 I、L、O、U */

  /* 转大写，去掉空格、连字符与下划线 */
  function normalizeCode(raw) { return String(raw == null ? '' : raw).replace(/[\s\-_]/g, '').toUpperCase(); }

  /* 原型演示用的随机授权码：前缀 + 4 组 5 位。真实项目由后端用 secrets 生成 */
  function randomCode(prefix) {
    var body = '';
    for (var i = 0; i < 20; i++) body += CODE_ALPHABET.charAt(Math.floor(Math.random() * CODE_ALPHABET.length));
    return prefix + '-' + body.match(/.{1,5}/g).join('-');
  }

  /* 是否含 n 个连续递增或递减的字符，如 1234、ABCD、DCBA */
  function hasRun(text, n) {
    var steps = [];
    for (var i = 0; i < text.length - 1; i++) steps.push(text.charCodeAt(i + 1) - text.charCodeAt(i));
    return steps.some(function (s, i) {
      var seg = steps.slice(i, i + n - 1);
      return seg.length === n - 1 && s !== 0 && seg.every(function (x) { return x === s; });
    });
  }

  /* 自定义授权码的规则：返回不符合的原因，空串表示通过 */
  function checkCustom(raw) {
    var code = normalizeCode(raw);
    if (code.length < 8 || code.length > 32) return '长度需要在 8–32 位之间，目前 ' + code.length + ' 位';
    if (!/^[A-Z0-9]+$/.test(code)) return '只能包含字母与数字';
    if (!/[A-Z]/.test(code)) return '需要至少包含一个字母';
    if (!/[0-9]/.test(code)) return '需要至少包含一个数字';
    if (/(.)\1{3}/.test(code)) return '同一字符不能连续出现 4 次';
    if (hasRun(code, 4)) return '不能包含连续递增或递减的 4 位，如 1234、ABCD';
    return '';
  }

  /* 分钟 → "7 天" / "12 小时" / "90 分钟" */
  function durationLabel(minutes) {
    if (minutes % 1440 === 0) return (minutes / 1440) + ' 天';
    if (minutes % 60 === 0) return (minutes / 60) + ' 小时';
    return minutes + ' 分钟';
  }

  /* ---------- 带圈序号 ----------
     组件用计算属性 mk 给出当前要标的序号表（键 → 序号）。模板里 m(key) 取序号（没有就返回 null，不输出 data-n），
     mc(key, 位置) 取类名：位置是 pm-in / pm-r 这类修饰类，省略时序号画在左上角外侧。
     手机图里的序号多带一个 mm 类：只在手机宽度的画布上显示；桌面图的序号在手机画布上不显示，两套互不干扰。 */
  var MarkMixin = {
    methods: {
      m: function (key) { return (this.mk && this.mk[key]) || null; },
      mc: function (key, pos) {
        var n = this.m(key);
        return n ? ['pm', pos, this.$view.mobile ? 'mm' : ''].join(' ').replace(/\s+/g, ' ').trim() : null;
      }
    }
  };

  /* ---------- 可复用组件 ---------- */
  var PARTS = {

    /* 后台外壳：桌面 = 左侧导航 + 顶栏 + 内容区；平板 / 小窗口 = 导航收成一列图标；
       手机 = 不显示左侧导航，顶栏只留菜单按钮、页面标题、通知与头像，导航收进左侧抽屉（navOpen = 默认打开抽屉） */
    'admin-frame': {
      template: '#tpl-admin-frame',
      props: { active: { type: String, required: true }, marks: { type: String, default: null }, navOpen: { type: Boolean, default: false } },
      data: function () { return { nav: this.navOpen }; },
      computed: {
        openeds: function () { return [this.active.split('-')[0]]; },
        collapsed: function () { return this.$view.compact && !this.$view.mobile; },
        /* 手机顶栏显示当前页面名称 */
        pageTitle: function () {
          var titles = { dashboard: '工作台', 'app-list': '应用列表', 'auth-code': '授权码管理', 'auth-assign': '授权权限分配', 'proxy-nginx': 'Nginx 配置管理' };
          return titles[this.active] || this.active;
        },
        mk: function () {
          if (this.$view.mobile) return this.marks === 'm' && this.nav ? { nav: 1, tools: 2, user: 3 } : { menu: 1 };
          return this.marks === 'shell' ? { side: 1, head: 2 } : {};
        }
      }
    },

    /* 后台导航菜单：左侧导航栏与手机上的导航抽屉共用 */
    'af-menu': {
      template: '#tpl-af-menu',
      props: { active: { type: String, required: true }, openeds: { type: Array, default: function () { return []; } }, collapsed: { type: Boolean, default: false } }
    },

    /* 登录类页面的左右分栏：左侧品牌区（浅色极光），右侧表单 */
    'auth-shell': {
      template: '#tpl-auth-shell',
      props: {
        title: String, sub: String, feats: { type: Array, default: function () { return []; } },
        notice: { type: String, default: '' },                 /* 页脚里版权后面的说明 */
        marks: { type: String, default: null }                 /* 'verify' = 授权验证页：给语言开关与备案号标序号 */
      },
      computed: {
        /* 带圈序号：验证页 = 语言开关与备案号；手机图（验证页、登录页）= 标题区、表单、备案页脚 */
        mk: function () { return this.$view.mobile ? { hero: 1, form: 2, beian: 3 } : (this.marks === 'verify' ? { lang: 5, beian: 6 } : {}); }
      }
    },

    /* 语言开关（中文 / EN），门户顶栏、验证页、登录页、后台顶栏各放一个 */
    'lang-switch': { template: '#tpl-lang-switch' },

    /* 应用列表（图 3、图 6 共用） */
    'app-list-page': {
      template: '#tpl-app-list-page',
      props: { marks: { type: String, default: null }, drawerOpen: { type: Boolean, default: false }, noMarks: { type: Boolean, default: false } },
      data: function () {
        return {
          q: '', group: '', state: '', page: 1, size: 5,
          drawer: this.drawerOpen,
          form: { name: '数据管理系统', code: 'DATA_SYS', group: '数据管理', desc: '业务数据的录入、查询与维护',
                  path: '/data', target: 'http://10.0.0.11:8081', mode: 'strip', ws: false },
          cfgText: CFG_TEXT, healthText: HEALTH_TEXT
        };
      },
      computed: {
        nameModel: { get: function () { return this.$tt(this.form.name); }, set: function (v) { this.form.name = v; } },
        descModel: { get: function () { return this.$tt(this.form.desc); }, set: function (v) { this.form.desc = v; } },
        groups: function () { return Array.from(new Set(this.$d.apps.map(function (a) { return a.group; }))); },
        enabledCount: function () { return this.$d.apps.filter(function (a) { return a.enabled; }).length; },
        filtered: function () {
          var q = this.q.trim().toLowerCase(), g = this.group, s = this.state;
          return this.$d.apps.filter(function (a) {
            if (q && (a.name + a.code + a.path).toLowerCase().indexOf(q) < 0) return false;
            if (g && a.group !== g) return false;
            if (s === 'on' && !a.enabled) return false;
            if (s === 'off' && a.enabled) return false;
            return true;
          });
        },
        paged: function () {
          var start = (this.page - 1) * this.size;
          return this.filtered.slice(start, start + this.size);
        },
        /* 带圈序号：桌面图 shell = 布局与列表骨架，drawer = 新增应用抽屉；
           手机图 m = 菜单按钮（在外壳上）、筛选区、应用卡片、行内操作 */
        mk: function () {
          if (this.$view.mobile) return this.noMarks ? {} : { search: 2, list: 3, actions: 4 };   /* noMarks：导航抽屉那张图只标抽屉 */
          return { shell: { search: 3, toolbar: 4, table: 5, pager: 6 }, drawer: { cfg: 2, precheck: 3 } }[this.marks] || {};
        }
      },
      watch: {
        filtered: function () {
          var last = Math.max(1, Math.ceil(this.filtered.length / this.size));
          if (this.page > last) this.page = 1;
        }
      },
      methods: {
        reset: function () { this.q = ''; this.group = ''; this.state = ''; this.page = 1; },
        save: function () {
          this.drawer = false;
          ElMessage({ message: '已保存：应用已创建，主代理规则待发布', type: 'success' });
        }
      }
    },

    /* 工作台 */
    'dashboard-page': {
      template: '#tpl-dashboard-page',
      data: function () {
        return {
          stats: [
            { key: 'apps', label: '应用总数', value: 6, tone: 'indigo', icon: 'Grid', note: '启用 5' },
            { key: 'on', label: '启用中', value: 5, tone: 'cyan', icon: 'CircleCheck', note: '停用 1' },
            { key: 'bad', label: '异常应用', value: 1, tone: 'rose', icon: 'WarningFilled', note: '需处理' },
            { key: 'codes', label: '正常授权码', value: 9, tone: 'violet', icon: 'Key', note: '共 13 个' },
            { key: 'soon', label: '7 天内过期', value: 2, tone: 'amber', icon: 'Clock', note: '全部授权码' }
          ],
          healthText: HEALTH_TEXT
        };
      },
      computed: {
        /* 带圈序号：桌面图 = 统计卡、Nginx 状态卡；手机图 = 菜单按钮（在外壳上）、统计卡、应用运行状态列表 */
        mk: function () { return this.$view.mobile ? { stat: 2, health: 3 } : { stat: 1, nginx: 2 }; },
        healthRows: function () {
          return this.$d.apps.filter(function (a) { return a.enabled; })
            .sort(function (a, b) { return (a.health === 'bad' ? 0 : 1) - (b.health === 'bad' ? 0 : 1); });
        }
      },
      methods: {
        latColor: function (row) { return row.latPct > 60 ? '#f59e0b' : '#22c55e'; }
      }
    },

    /* 授权码管理 */
    'auth-code-page': {
      template: '#tpl-auth-code-page',
      props: { dialogOpen: { type: Boolean, default: false }, genOpen: { type: Boolean, default: false } },
      data: function () {
        return {
          q: '', status: '', page: 1, size: 5,
          dialog: this.dialogOpen, gen: this.genOpen, statusText: STATUS_TEXT,
          form: { name: '合作伙伴-A', kind: 'generated', prefix: 'UAMP', count: 1, custom: '', duration: 10080, customHours: 72, concurrent: 5 },
          codes: ['UAMP-ABCDE-FGHIJ-KLMNP'], lastKind: 'generated',
          durations: [
            { value: 120, label: '2 小时' }, { value: 720, label: '12 小时' }, { value: 1440, label: '1 天' },
            { value: 10080, label: '7 天' }, { value: 43200, label: '30 天' }
          ]
        };
      },
      computed: {
        nameModel: { get: function () { return this.$tt(this.form.name); }, set: function (v) { this.form.name = v; } },
        filtered: function () {
          var q = this.q.trim().toLowerCase(), s = this.status;
          return this.$d.codes.filter(function (c) {
            if (q && (c.name + c.mask).toLowerCase().indexOf(q) < 0) return false;
            if (s && c.status !== s) return false;
            return true;
          });
        },
        paged: function () {
          var start = (this.page - 1) * this.size;
          return this.filtered.slice(start, start + this.size);
        },
        customError: function () { return checkCustom(this.form.custom); },
        customHint: function () {
          if (!this.form.custom.trim()) return '8–32 位，只能包含字母与数字，并且至少各有一个';
          return this.customError || '符合规则，保存为 ' + normalizeCode(this.form.custom);
        },
        durationMinutes: function () { return this.form.duration || Math.round(this.form.customHours * 60); },
        durationLabel: function () { return durationLabel(this.durationMinutes); },
        /* 带圈序号：桌面图 = 生成按钮、结果弹窗的提示与元信息、会话时长；
           手机图 = 生成对话框里的生成方式与会话时长，或者列表页的菜单按钮（在外壳上）、筛选区、授权码卡片、行内操作 */
        mk: function () {
          if (this.$view.mobile) return this.gen ? { kind: 1, dur: 2 } : { search: 2, list: 3, actions: 4 };
          return { gen: 1, tip: 2, dur: 3, meta: 3 };
        }
      },
      watch: {
        filtered: function () {
          var last = Math.max(1, Math.ceil(this.filtered.length / this.size));
          if (this.page > last) this.page = 1;
        }
      },
      methods: {
        reset: function () { this.q = ''; this.status = ''; this.page = 1; },
        openGen: function () { this.dialog = false; this.gen = true; },
        makeCodes: function () {
          var f = this.form;
          if (f.kind === 'custom') return [normalizeCode(f.custom)];
          var n = Math.min(100, Math.max(1, f.count || 1)), prefix = normalizeCode(f.prefix) || 'UAMP', out = [];
          for (var i = 0; i < n; i++) out.push(randomCode(prefix));
          return out;
        },
        generate: function () {
          this.lastKind = this.form.kind;
          this.codes = this.makeCodes();
          this.gen = false;
          this.dialog = true;
        },
        /* 重新生成：作废刚生成的这一批，按相同设置再生成一批 */
        regenerate: function () {
          var self = this;
          ElMessageBox.confirm('重新生成会作废刚生成的这 ' + this.codes.length + ' 个授权码（它们还没有分发出去），并按相同的设置再生成一批。', '重新生成', {
            confirmButtonText: '重新生成', cancelButtonText: '取消', type: 'warning'
          }).then(function () {
            self.codes = self.makeCodes();
            ElMessage({ message: '已重新生成，刚才那一批已作废', type: 'success' });
          }).catch(function () { /* 取消 */ });
        },
        copy: function (i) {
          var all = i < 0, text = all ? this.codes.join('\n') : this.codes[i];
          var done = function () { ElMessage({ message: all ? '已复制全部授权码' : '授权码已复制', type: 'success' }); };
          if (navigator.clipboard && navigator.clipboard.writeText) {
            navigator.clipboard.writeText(text).then(done, function () { ElMessage({ message: '复制失败，请手动选择复制', type: 'warning' }); });
          } else {
            done();
          }
        }
      }
    },

    /* 授权权限分配 */
    'assign-page': {
      template: '#tpl-assign-page',
      data: function () { return { mode: 'code', kw: '', current: 'c1', checked: 2, statusText: STATUS_TEXT }; },
      computed: {
        leftList: function () {
          var kw = this.kw.trim().toLowerCase(), self = this;
          var rows = this.mode === 'code'
            ? this.$d.codes.slice(0, 5).map(function (c) {
                return { id: 'c' + c.id, name: c.name, sub: c.mask, status: c.status, tone: self.toneOf(c.id) };
              })
            : this.$d.apps.map(function (a) {
                return { id: 'a' + a.id, name: a.name, sub: a.path, status: a.enabled ? 'ok' : 'mute', tone: a.tone, icon: a.icon };
              });
          if (!kw) return rows;
          return rows.filter(function (r) { return (r.name + r.sub).toLowerCase().indexOf(kw) >= 0; });
        },
        treeData: function () { return this.mode === 'code' ? this.$d.treeApps : this.$d.treeCodes; },
        defaultKeys: function () { return this.mode === 'code' ? this.$d.checkedApps : this.$d.checkedCodes; },
        currentName: function () {
          var id = this.current, hit = null;
          this.leftList.forEach(function (r) { if (r.id === id) hit = r; });
          return hit ? hit.name : '';
        }
      },
      watch: {
        mode: function () { this.current = this.mode === 'code' ? 'c1' : 'a1'; this.kw = ''; }
      },
      methods: {
        toneOf: function (n) { return ['indigo', 'violet', 'cyan', 'slate', 'rose'][(n - 1) % 5]; },
        onCheck: function () {
          var tree = this.$refs.tree;
          this.checked = tree ? tree.getCheckedNodes(true).length : 0;
        },
        save: function () {
          ElMessage({ message: '已保存：授权已更新，' + (this.mode === 'code' ? '1' : '0') + ' 个在线会话下次请求即按新权限判断', type: 'success' });
        }
      }
    },

    /* Nginx 配置管理 */
    'nginx-page': {
      template: '#tpl-nginx-page',
      data: function () {
        return {
          tab: 'preview', publishDlg: false, ack: false,
          cards: [
            { label: 'Nginx 服务', value: '运行中', tone: 'green', icon: 'Odometer', note: '1.27.3 · 已运行 36 天' },
            { label: '当前生效版本', value: 'v23', tone: 'indigo', icon: 'Stamp', note: '2026-11-25 20:00 · admin' },
            { label: '待发布变更', value: '2 条', tone: 'amber', icon: 'EditPen', note: '新增 1 · 修改 1' },
            { label: '上次校验', value: '通过', tone: 'teal', icon: 'CircleCheckFilled', note: '2 分钟前 · 34 条规则' },
            { label: 'Agent 连接', value: '正常', tone: 'cyan', icon: 'Connection', note: '响应 4 ms' }
          ]
        };
      },
      methods: {
        openPublish: function () { this.ack = false; this.publishDlg = true; },
        publish: function () {
          this.publishDlg = false;
          ElMessage({ message: '原型示意：校验 → 发布 → 验证，完成后以通知报告结果', type: 'success' });
        }
      }
    }
  };

  /* ---------- 每张原型图的根组件 ---------- */
  var SCREENS = {

    'portal-verify': {
      template: '#scr-portal-verify',
      data: function () {
        return {
          code: 'UAMP-ABCDE-FGHIJ-KLMNP', loading: false,
          feats: [
            { tone: 'indigo', icon: 'Key', text: '一次验证', desc: '不用逐个记每个应用的账号' },
            { tone: 'pink', icon: 'Lock', text: '按需授权', desc: '只看得到被授权的应用' },
            { tone: 'cyan', icon: 'Document', text: '全程留痕', desc: '每次访问都有记录可查' }
          ]
        };
      },
      methods: {
        submit: function () {
          var self = this;
          if (this.loading) return;
          this.loading = true;                                   /* 提交期间按钮置灰并显示加载 */
          setTimeout(function () { self.loading = false; }, 900);
        }
      }
    },

    'portal-home': {
      template: '#scr-portal-home',
      props: { sheetOpen: { type: Boolean, default: false } },      /* 手机图：默认打开会话信息面板 */
      data: function () { return { drawer: this.sheetOpen }; },
      computed: {
        /* 带圈序号：桌面图 = 顶栏、分组标题、应用卡片、语言开关、备案号；手机图 = 顶栏、应用卡片、备案号 */
        /* 默认打开会话面板的那张手机图不标序号 */
        mk: function () {
          if (this.$view.mobile) return this.sheetOpen ? {} : { top: 1, cards: 2, beian: 3 };
          return { top: 1, group: 2, cards: 3, lang: 4, beian: 5 };
        },
        groups: function () {
          return this.$d.portalGroups.map(function (g) {
            return { name: g.name, tone: g.tone, apps: g.ids.map(function (id) {
              return D.apps.filter(function (a) { return a.id === id; })[0];
            }) };
          });
        },
        appCount: function () { return this.$d.portalGroups.reduce(function (n, g) { return n + g.ids.length; }, 0); }
      },
      methods: {
        logout: function () {
          ElMessageBox.confirm('退出后需要重新输入授权码才能进入，确定退出吗？', '退出登录', {
            confirmButtonText: '退出', cancelButtonText: '取消', type: 'warning'
          }).catch(function () { /* 取消 */ });
        }
      }
    },

    'app-list': {
      template: '#scr-app-list',
      props: { marks: { type: String, default: null }, drawerOpen: { type: Boolean, default: false }, navOpen: { type: Boolean, default: false } }
    },

    'admin-login': {
      template: '#scr-admin-login',
      data: function () {
        return {
          user: 'admin', pwd: '', locked: true, err: '',
          feats: [
            { tone: 'cyan', icon: 'Grid', text: '应用接入', desc: '填目标地址即可上线，配置自动生成' },
            { tone: 'violet', icon: 'Key', text: '授权签发', desc: '授权码只存摘要，随时延期或作废' },
            { tone: 'amber', icon: 'Upload', text: '安全发布', desc: '校验、备份、发布、回滚一步不落' }
          ]
        };
      },
      methods: {
        doLogin: function () {
          this.locked = false;
          this.err = '用户名或密码错误，还可尝试 4 次';
        }
      }
    },

    dashboard: { template: '#scr-dashboard' },

    'auth-code': {
      template: '#scr-auth-code',
      props: { dialogOpen: { type: Boolean, default: false }, genOpen: { type: Boolean, default: false } }
    },

    assign: { template: '#scr-assign' },

    nginx: { template: '#scr-nginx' },

    /* 正文表格里的标签示例 */
    'tag-ok': { template: '<el-tag class="st st-ok" effect="plain">正常</el-tag>' },
    'tag-warn': { template: '<el-tag class="st st-warn" effect="plain">待发布</el-tag>' },
    'tag-bad': { template: '<el-tag class="st st-bad" effect="plain">已禁用</el-tag>' },
    'tag-mute': { template: '<el-tag class="st st-mute" effect="plain">未检测</el-tag>' }
  };

  /* ---------- 手机原型图 ----------
     文档里写成 <figure class="proto-fig phone" data-url="地址栏文字">，里面照常放 .proto-scroll 与 .proto。
     这里给画布包一层手机机身：状态栏、地址栏、Home 条。屏幕宽 390px，画布按宽度落在"手机"断点上，
     页面自动变成手机布局，与桌面图共用同一套模板。 */
  var PHONE_SYS =
    '<svg width="18" height="12" viewBox="0 0 18 12"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="5" y="5.5" width="3" height="6.5" rx="1"/>' +
    '<rect x="10" y="3" width="3" height="9" rx="1"/><rect x="15" y="0" width="3" height="12" rx="1"/></svg>' +
    '<svg width="16" height="12" viewBox="0 0 16 12"><path d="M8 12 5.6 9.6a3.4 3.4 0 0 1 4.8 0Z"/>' +
    '<path d="M3.5 7.5a6.4 6.4 0 0 1 9 0l-1.5 1.5a4.3 4.3 0 0 0-6 0Z"/><path d="M.8 4.8a10.2 10.2 0 0 1 14.4 0l-1.5 1.5a8.1 8.1 0 0 0-11.4 0Z"/></svg>' +
    '<svg width="25" height="12" viewBox="0 0 25 12"><rect x=".5" y=".5" width="21" height="11" rx="3" fill="none" stroke="currentColor" stroke-opacity=".4"/>' +
    '<rect x="2" y="2" width="15" height="8" rx="1.5"/><path d="M23 4v4a2.2 2.2 0 0 0 0-4Z" fill-opacity=".4"/></svg>';
  var PHONE_LOCK =
    '<svg width="12" height="12" viewBox="0 0 12 12"><path d="M3 5V3.5a3 3 0 0 1 6 0V5h.5A1.5 1.5 0 0 1 11 6.5v4A1.5 1.5 0 0 1 9.5 12h-7A1.5 1.5 0 0 1 1 10.5v-4A1.5 1.5 0 0 1 2.5 5Zm1.5 0h3V3.5a1.5 1.5 0 0 0-3 0Z"/></svg>';
  function escapeHtml(s) {
    return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; });
  }
  document.querySelectorAll('.proto-fig.phone').forEach(function (fig) {
    var scroll = fig.querySelector('.proto-scroll');
    if (!scroll) return;
    var phone = document.createElement('div');
    phone.className = 'phone';
    phone.innerHTML =
      '<div class="phone-screen">' +
        '<div class="phone-status"><span>9:41</span><span class="phone-island"></span><span class="phone-sys">' + PHONE_SYS + '</span></div>' +
        '<div class="phone-addr">' + PHONE_LOCK + '<span>' + escapeHtml(fig.getAttribute('data-url') || '') + '</span></div>' +
      '</div>';
    var screen = phone.firstChild;
    scroll.replaceWith(phone);          /* 先把机身放进图里，再把画布移到屏幕中 */
    screen.appendChild(scroll);
    var home = document.createElement('div');
    home.className = 'phone-home';
    screen.appendChild(home);
  });

  /* ---------- 挂载 ---------- */
  var BP_MOBILE = 768, BP_COMPACT = 960;   /* 与 proto.css "十三" 里的断点一致：< 768 手机，768–959 平板 / 小窗口，≥ 960 桌面 */
  document.querySelectorAll('[data-proto]').forEach(function (el) {
    var name = el.getAttribute('data-proto');
    var options = SCREENS[name];
    if (!options) { console.error('[proto] 没有登记的原型：' + name); return; }

    var props = {};
    var raw = el.getAttribute('data-props');
    if (raw) {
      try { props = JSON.parse(raw); } catch (e) { console.error('[proto] data-props 不是合法 JSON：' + name); }
    }

    /* 视图状态：按画布宽度判断是不是手机 / 要不要收起导航。模板里用 $view.mobile 切换结构（表格换成卡片、导航换成抽屉），
       纯排布的变化由 proto.css 里的容器查询完成，两边用同一组断点。 */
    var view = reactive({ mobile: false, compact: false });
    function fit() {
      var w = el.clientWidth;
      view.mobile = w < BP_MOBILE;
      view.compact = w < BP_COMPACT;
    }

    /* 外面套一层 el-config-provider：Element Plus 的内置文案（分页、空数据等）跟随语言切换 */
    var wrap = {
      template: '<el-config-provider :locale="epLocale"><component :is="screen" v-bind="rootProps"></component></el-config-provider>',
      beforeCreate: function () { this.screen = options; },
      data: function () { return { rootProps: props }; },
      computed: { epLocale: function () { return LANG.now === 'en' ? enUs : zhCn; } }
    };

    var app = Vue.createApp(wrap);
    app.use(EP, { locale: zhCn });
    Object.keys(Icons).forEach(function (k) { app.component(k, Icons[k]); });
    Object.keys(PARTS).forEach(function (k) { app.component(k, PARTS[k]); });
    app.mixin(MarkMixin);
    app.config.globalProperties.$d = D;
    app.config.globalProperties.$lang = LANG;
    app.config.globalProperties.$setLang = setLang;
    app.config.globalProperties.$tt = sampleText;
    app.config.globalProperties.$view = view;
    app.config.errorHandler = function (err) { console.error('[proto] ' + name + ' 渲染出错', err); };
    app.mount(el);
    fit();
    new ResizeObserver(fit).observe(el);
    el.setAttribute('lang', LANG.now === 'en' ? 'en' : 'zh-CN');
    el.setAttribute('data-lang', LANG.now);
    if (LANG.now === 'en') walk(el);
  });
  langObserver.observe(document.body, {
    childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: I18N_ATTRS
  });

  /* ---------- 新标签页中按真实窗口大小查看：ui-prototype.html?full=<图的 id> ----------
     桌面图：铺满窗口。手机图：去掉机身，直接用浏览器窗口当屏幕（宽度上限 430px），
     用手机打开这个地址，看到的就是真实的手机布局。 */
  var full = new URLSearchParams(location.search).get('full');
  var fig = full && document.getElementById('fig-' + full);
  var phone = fig && fig.querySelector('.phone');
  var target = phone || (fig && fig.querySelector('.proto-scroll'));
  if (target) {
    var wrap = document.createElement('div');
    wrap.id = 'proto-full';
    wrap.appendChild(target);
    document.body.appendChild(wrap);
    document.body.classList.add('proto-full');
    if (phone) document.body.classList.add('proto-full-phone');
  }

  document.addEventListener('click', function (e) {
    var btn = e.target.closest && e.target.closest('.proto-open');
    if (!btn) return;
    var file = location.pathname.split('/').pop() || 'ui-prototype.html';
    window.open(file + '?full=' + btn.getAttribute('data-full'), '_blank');
  });
})();
