/* ============================================================
   proto.js —— 页面原型（ui-prototype.html）的示例数据与挂载逻辑
   依赖：vendor/ 下的 Vue、Element Plus、图标包、Vant，以及 proto-pages.js（在 ui-prototype.html 末尾按顺序引入）
   组成：
   - D        示例数据。响应式，原型里的筛选、勾选、开关直接读写它
   - PARTS    手写的 PC 页面组件（后台外壳、应用列表、授权码等），模板写在文档的 <script type="text/x-template"> 里
   - SCREENS  门户与登录页的 PC 组件；page 是每张原型图共用的根组件 PageRoot，正文里用 data-proto="page" 指定
   PC（含平板）用 Element Plus，手机用 Vant：PageRoot 按画布宽度决定渲染哪一套实现，
   页面清单与通用列表页的规格在 proto-pages.js，双端实现在本文件后半部分。
   改原型 = 改文档里的模板 + 改这里的示例数据，不需要构建
   ============================================================ */
(function () {
  'use strict';

  /* 排错用：地址带 ?debug=1 打开时，把渲染过程中的警告与错误收集到 window.__protoLog，方便逐张图核对 */
  if (/[?&]debug=1/.test(location.search)) {
    window.__protoLog = [];
    ['warn', 'error'].forEach(function (k) {
      var orig = console[k].bind(console);
      console[k] = function () {
        window.__protoLog.push(k + ': ' + Array.prototype.map.call(arguments, function (a) { return a && a.stack ? a.stack : String(a); }).join(' '));
        orig.apply(null, arguments);
      };
    });
    window.addEventListener('error', function (e) { window.__protoLog.push('uncaught: ' + e.message); });
    window.addEventListener('unhandledrejection', function (e) { window.__protoLog.push('unhandled: ' + ((e.reason && e.reason.message) || e.reason)); });
  }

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
    '回到顶部': 'Back to top',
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
    [/^(.+) → (.+)$/, function (m, a, b) { return (tr(a) || a) + ' → ' + b; }]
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
    if (out == null || out === core) return;
    ORIG_TEXT.set(node, src);
    /* "名称　值" 这种"标签 + 全角空格 + 值"的写法，英文里标签后面补一个冒号 */
    var labelled = /\u3000$/.test(src);
    var next = src.replace(core, out + (labelled ? ':' : '')).replace(/\u3000/g, ' ');
    /* 自己写回的内容记下来：MutationObserver 再次回调到同一节点、同一内容时直接跳过，不会反复触发 */
    node.__i18nText = next;
    if (next !== src) node.nodeValue = next;
  }
  function translateAttrs(el) {
    I18N_ATTRS.forEach(function (a) {
      var v = el.getAttribute(a);
      if (!v) return;
      var out = tr(v);
      if (out == null) return;
      if (!ORIG_ATTR.has(el)) ORIG_ATTR.set(el, {});
      ORIG_ATTR.get(el)[a] = v;
      var next = v.replace(v.trim(), out);
      if (next === v) return;
      if (!el.__i18nAttrs) el.__i18nAttrs = {};
      el.__i18nAttrs[a] = next;
      el.setAttribute(a, next);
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
    vantLang();                                                     /* Vant 组件自带的取消、确定等文案 */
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
      if (m.type === 'characterData') { if (m.target.__i18nText !== m.target.nodeValue) translateText(m.target); }
      else if (m.type === 'attributes') { if (!(m.target.__i18nAttrs && m.target.__i18nAttrs[m.attributeName] === m.target.getAttribute(m.attributeName))) translateAttrs(m.target); }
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

    /* 后台外壳（PC 与平板）：左侧导航 + 顶栏 + 内容区，整体固定为一屏高，内容区 .af-main 自己滚动，
       右下角是回到顶部（backtop = false 时不画：列表页有自己的回到顶部，跟随表体滚动）。
       平板 / 小窗口时导航收成一列图标。手机端的外壳是 Vant 版的 m-frame */
    'admin-frame': {
      template: '#tpl-admin-frame',
      props: { active: { type: String, required: true }, marks: { type: String, default: null }, backtop: { type: Boolean, default: true } },
      computed: {
        openeds: function () { return [this.active.split('-')[0]]; },
        collapsed: function () { return this.$view.compact; },
        /* 带圈序号：shell = 布局与列表骨架（1 左侧导航、2 顶栏；3–6 在应用列表页里） */
        mk: function () { return this.marks === 'shell' ? { side: 1, head: 2 } : {}; }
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
        /* 带圈序号：验证页 = 语言开关与备案号（手机上的 Vant 版在 m-verify 里自己标） */
        mk: function () { return this.marks === 'verify' ? { lang: 5, beian: 6 } : {}; }
      }
    },

    /* 语言开关（中文 / EN），门户顶栏、验证页、登录页、后台顶栏各放一个 */
    'lang-switch': { template: '#tpl-lang-switch' },

    /* 应用列表（PC 与平板）。marks：shell = 标布局与列表骨架，drawer = 标抽屉里的序号；
       drawerOpen = 默认打开"新增应用"，editId = 打开该应用的"编辑应用"。手机端是 Vant 版的 m-page（规格在 proto-pages.js） */
    'app-list-page': {
      template: '#tpl-app-list-page',
      props: { marks: { type: String, default: null }, drawerOpen: { type: Boolean, default: false }, editId: { type: Number, default: 0 } },
      data: function () {
        var id = this.editId;
        var app = D.apps.filter(function (a) { return a.id === id; })[0] || null;
        return {
          q: '', group: '', state: '', page: 1, size: 5,
          editing: app, drawer: this.drawerOpen || !!app, form: appForm(app),
          cfgText: CFG_TEXT, healthText: HEALTH_TEXT
        };
      },
      computed: {
        nameModel: { get: function () { return this.$tt(this.form.name); }, set: function (v) { this.form.name = v; } },
        descModel: { get: function () { return this.$tt(this.form.desc); }, set: function (v) { this.form.desc = v; } },
        groups: function () { return Array.from(new Set(this.$d.apps.map(function (a) { return a.group; }))); },
        enabledCount: function () { return this.$d.apps.filter(function (a) { return a.enabled; }).length; },
        filtered: function () {
          var q = this.q.trim().toLowerCase(), g = this.group, st = this.state;
          return this.$d.apps.filter(function (a) {
            if (q && (a.name + a.code + a.path).toLowerCase().indexOf(q) < 0) return false;
            if (g && a.group !== g) return false;
            if (st === 'on' && !a.enabled) return false;
            if (st === 'off' && a.enabled) return false;
            return true;
          });
        },
        paged: function () {
          var start = (this.page - 1) * this.size;
          return this.filtered.slice(start, start + this.size);
        },
        /* 带圈序号：shell = 检索区、工具栏、表格、分页（1、2 在外壳上）；drawer = 接入配置、预检、应用图标（1 是抽屉标题） */
        mk: function () {
          return { shell: { search: 3, toolbar: 4, table: 5, pager: 6 }, drawer: { cfg: 2, precheck: 3, icon: 4 } }[this.marks] || {};
        }
      },
      watch: {
        filtered: function () {
          var last = Math.max(1, Math.ceil(this.filtered.length / this.size));
          if (this.page > last) this.page = 1;
        }
      },
      methods: {
        search: function () { this.page = 1; },
        reset: function () { this.q = ''; this.group = ''; this.state = ''; this.page = 1; },
        create: function () { this.editing = null; this.form = appForm(null); this.drawer = true; },
        edit: function (row) { this.editing = row; this.form = appForm(row); this.drawer = true; },
        run: function (key, row) {
          var name = row.name;
          if (key === 'toggle') return ElMessage({ message: (row.enabled ? '已启用：' : '已停用：') + name, type: 'success' });
          if (key === 'check') return ElMessage({ message: '原型示意：已触发健康检查，几秒后刷新结果', type: 'info' });
          if (key === 'probe') return ElMessage({ message: '原型示意：重新探测' + name + '的图标', type: 'info' });
          if (key === 'delete') {
            return ElMessageBox.confirm('确定删除“' + name + '”吗？关联 2 个授权码与 1 条代理规则会一并停用，需要重新发布配置。', '删除应用', {
              confirmButtonText: '删除', cancelButtonText: '取消', type: 'warning'
            }).catch(function () { /* 取消 */ });
          }
          return ElMessage({ message: '原型示意：打开' + name + '的代理规则', type: 'info' });
        },
        save: function () {
          this.drawer = false;
          ElMessage({ message: this.editing ? '已保存：修改已生效' : '已保存：应用已创建，主代理规则待发布', type: 'success' });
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
        /* 带圈序号：统计卡、Nginx 状态卡 */
        mk: function () { return { stat: 1, nginx: 2 }; },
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
        /* 带圈序号：生成按钮、结果弹窗的提示与元信息、会话时长 */
        mk: function () { return { gen: 1, tip: 2, dur: 3, meta: 3 }; }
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
      template: '#tpl-portal-verify-pc',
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
      template: '#tpl-portal-home-pc',
      data: function () { return { drawer: false }; },
      computed: {
        /* 带圈序号：顶栏、分组标题、应用卡片、语言开关、备案号、进管理后台的入口 */
        mk: function () { return { top: 1, group: 2, cards: 3, lang: 4, beian: 5, admin: 6 }; },
        groups: function () {
          return this.$d.portalGroups.map(function (g) {
            return { name: g.name, tone: g.tone, apps: g.ids.map(function (id) {
              var a = D.apps.filter(function (x) { return x.id === id; })[0];
              return Object.assign({}, a, { ico: appIco(id) });
            }) };
          });
        },
        appCount: function () { return this.$d.portalGroups.reduce(function (n, g) { return n + g.ids.length; }, 0); }
      },
      methods: {
        /* 进管理后台：新标签页打开 /admin/login；已经登录过的管理员会直接进入工作台 */
        goAdmin: function () { ElMessage({ message: '原型示意：在新标签页打开管理后台登录页', type: 'info' }); },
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
      template: '#tpl-admin-login-pc',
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

  /* ============================================================
     双端实现：PC 与平板用 Element Plus，手机用 Vant
     ------------------------------------------------------------
     每张后台与门户原型图的根组件都是 PageRoot，按画布宽度决定渲染哪一套实现：
       宽 ≥ 768  PC（含平板）：PAGES[key].pc 指定的组件，默认是通用列表页 pc-page，外面套后台外壳 admin-frame
       宽 < 768  手机：      PAGES[key].m 指定的组件，默认是通用列表页 m-page，外壳由组件自己带（m-frame）
     通用列表页、表单、详情按 proto-pages.js 里的页面规格渲染：PC 与手机共用同一份规格、同一份示例数据和操作逻辑，
     对应真实项目里"一份路由 / 接口 / 状态，两套视图"的做法（见前端工程结构）。
     ============================================================ */
  var Vant = window.vant;
  var PP = window.PROTO_PAGES;
  if (!Vant || !PP) console.error('[proto] vendor/vant 或 proto-pages.js 没有加载，通用页面无法渲染');
  var MENU = PP ? PP.MENU : [], PAGES = PP ? PP.PAGES : {}, X = PP ? PP.X : {}, TAG = PP ? PP.TAG : {}, FAV = PP ? PP.FAV : {};
  if (PP && PP.EN) Object.assign(EN, PP.EN);
  EN_RULES.push(
    [/^原型示意：(.+)$/, function (m, rest) { return 'Prototype demo: ' + tr(rest); }],
    [/^(?:打开|进入)(.+)$/, function (m, name) { return 'open ' + tr(name); }],
    [/^(.+) 上移一位$/, function (m, n) { return tr(n) + ' moved up'; }],
    [/^(.+) 下移一位$/, function (m, n) { return tr(n) + ' moved down'; }],
    [/^(已启用|已停用)：(.+)$/, function (m, a, n) { return (a === '已启用' ? 'Enabled: ' : 'Disabled: ') + tr(n); }],
    [/^确定删除“(.+)”吗？(.*)$/, function (m, n, rest) { return 'Delete "' + tr(n) + '"?' + (rest ? ' ' + tr(rest) : ''); }],
    [/^将把线上配置回滚到 (v\d+)（(.+)）。回滚后立即生效，并记入发布记录。$/,
      function (m, v, t) { return 'This rolls the live config back to ' + v + ' (' + t + '). It takes effect immediately and is recorded in the publish log.'; }],
    [/^有 (\d+) 项未保存$/, function (m, n) { return n + ' unsaved'; }],
    [/^(.+) (\d+) 项$/, function (m, n, k) { return tr(n) + ' · ' + k + ' items'; }],
    [/^(\d+) 行$/, function (m, n) { return n + ' lines'; }],
    [/^最近 (\d+) 行 · 刷新于 (.+)$/, function (m, n, t) { return 'Last ' + n + ' lines · refreshed ' + t; }],
    [/^启动于 (.+) · 已运行 (\d+) 天$/, function (m, t, n) { return 'started ' + t + ' · up ' + n + ' days'; }],
    [/^累计重载 (\d+) 次 · 由配置发布触发$/, function (m, n) { return n + ' reloads in total · triggered by config publishing'; }],
    [/^哈希 (.+) · 与当前版本一致$/, function (m, h) { return 'hash ' + h + ' · matches the live file'; }],
    [/^启动 (.+) · 父进程 (\d+)$/, function (m, t, p) { return 'started ' + t + ' · parent ' + p; }],
    [/^探测于 (.+)$/, function (m, t) { return 'probed ' + t; }],
    [/^对比 v23 与 v22：修改 (\d+) 处、新增 (\d+) 处（橙色是修改，绿色是新增）$/,
      function (m, a, b) { return 'v23 vs v22: ' + a + ' changed, ' + b + ' added (orange = changed, green = added)'; }],
    [/^对比 v23 与 v22：修改 (\d+) 处、新增 (\d+) 处$/, function (m, a, b) { return 'v23 vs v22: ' + a + ' changed, ' + b + ' added'; }],
    [/^(.+)的代理规则$/, function (m, n) { return tr(n) + ' proxy rules'; }],
    [/^重新探测(.+)的图标$/, function (m, n) { return 'Re-probe ' + tr(n) + "'s icon"; }],
    [/^(.+)的图标$/, function (m, n) { return tr(n) + "'s icon"; }],
    [/^确定删除“(.+)”吗？关联 (\d+) 个授权码与 (\d+) 条代理规则会一并停用，需要重新发布配置。$/,
      function (m, n, a, b) { return 'Delete "' + tr(n) + '"? ' + a + ' related codes and ' + b + ' proxy rule(s) will be disabled together, and the config must be published again.'; }],
    [/^重载当前生效的配置 (v\d+)，不改变配置文件。确定继续吗？$/, function (m, v) { return 'Reload the live config ' + v + ' without changing the file. Continue?'; }],
    [/^探测完成：(.+)$/, function (m, rest) { return 'Probe finished: ' + tr(rest); }],
    [/^(已开启|已关闭)：(.+)$/, function (m, a, rest) { return (a === '已开启' ? 'On: ' : 'Off: ') + tr(rest); }],
    [/^已保存 (\d+) 项参数，缓存已刷新$/, function (m, n) { return 'Saved ' + n + ' parameter(s); cache refreshed'; }],
    /* EN_RULES:BEGIN */
    [/^(\d+) 项$/, function (m, n) { return n + (n === '1' ? ' item' : ' items'); }],
    [/^(\d+) 个$/, function (m) { return m[1]; }],
    [/^共 (\d+) 条$/, function (m, n) { return 'Total ' + n; }],
    [/^保存后立即影响 (\d+) 个在线会话$/, function (m, n) { return 'Saving affects ' + n + ' online session(s) immediately'; }],
    [/^当前授权码可访问 (\d+) 个应用$/, function (m, n) { return 'This code can access ' + n + (n === '1' ? ' app' : ' apps'); }],
    [/^累计重载 (\d+) 次$/, function (m, n) { return n + ' reloads in total'; }],
    [/^哈希 (.+) · 与线上一致$/, function (m, h) { return 'hash ' + h + ' · matches the live config'; }],
    [/^发布配置 (v\d+) · (\d+) 条规则$/, function (m, v, n) { return 'Published config ' + v + ' · ' + n + ' rules'; }],
    [/^与线上不一致 (\d+) 处$/, function (m, n) { return 'differs from the live config in ' + n + ' place(s)'; }],
    [/^响应 ([\d.]+ ms)$/, function (m, t) { return t; }],
    [/^(修改|新增) · (.+)$/, function (m, a, x) { return (a === '修改' ? 'Changed' : 'New') + ' · ' + tr(x); }],
    [/^生成授权码 (\d+) 个：(.+)$/, function (m, n, x) { return n + ' code(s) generated: ' + tr(x); }],
    [/^登录失败：(.+)$/, function (m, x) { return 'Login failed: ' + tr(x); }],
    [/^校验失败：(.+)$/, function (m, x) { return 'Validation failed: ' + tr(x); }],
    [/^(.+) 第 (\d+) 行语法错误$/, function (m, f, n) { return f + ' line ' + n + ': syntax error'; }],
    [/^编辑代理规则：(.+)$/, function (m, x) { return 'Edit proxy rule: ' + tr(x); }],
    [/^读取超时 (.+)$/, function (m, x) { return 'read timeout ' + x; }],
    [/^启动 (.+) · 父进程 (.+)$/, function (m, t, p) { return 'started ' + t + ' · parent ' + p; }],
    [/^异常 (\d+)$/, function (m, n) { return tr('异常') + ' ' + n; }],
    [/^重新探测图标：(.+)$/, function (m, x) { return 'Re-probe icon: ' + tr(x); }],
    [/^停用管理员：(.+)$/, function (m, x) { return 'Administrator disabled: ' + tr(x); }],
    [/^数据每 (\d+) 秒刷新 · (.+?) 星期(.)$/, function (m, n, t, w) { return 'Refreshes every ' + n + ' s · ' + t + ' ' + WEEKDAY['星期' + w]; }],
    [/^最近一次异常：(.+)$/, function (m, x) { return 'Last error: ' + x; }],
    [/^版本(内容|对比) · ?(v\d+)?$/, function (m, a, v) { return (a === '内容' ? 'Version' : 'Compare') + (v ? ' · ' + v : ''); }],
    [/^最近 (\d+) 行$/, function (m, n) { return 'Last ' + n + ' lines'; }],
    [/^已保存：(.+)$/, function (m, x) { return 'Saved. ' + tr(x); }],
    [/^没有符合条件的(.+)$/, function (m, x) { var t = tr(x) || x; return 'No matching ' + t.charAt(0).toLowerCase() + t.slice(1); }],
    /* EN_RULES:END */
    /* 兜底："A · B" 两段各自翻译 */
    /* 两段都还没译文时返回 null（保持原文），不要拼出 "null · xxx" */
    [/^(.+?) · (.+)$/, function (m, a, b) { var ta = tr(a), tb = tr(b); return (ta || tb) ? (ta || a) + ' · ' + (tb || b) : null; }]
  );

  /* Vant 组件自带的文案（取消、确定、加载中等）跟着语言切换 */
  var VANT_EN = { name: 'Name', tel: 'Phone', save: 'Save', clear: 'Clear', undo: 'Undo', cancel: 'Cancel', confirm: 'OK', delete: 'Delete', loading: 'Loading...', noData: 'No data' };
  function vantLang() { if (Vant && Vant.Locale) Vant.Locale.use(LANG.now === 'en' ? 'en-US' : 'zh-CN', LANG.now === 'en' ? VANT_EN : {}); }

  function findPage(key) { return PAGES[key] || {}; }
  /* 某个应用在原型里的图标（data URL）；真实项目里是接口返回的 base64 图标 */
  function appIco(id) { var r = X.appIcons && X.appIcons[id]; return r ? r.ico : ''; }
  /* 应用表单的数据：a 为空是新增 */
  function appForm(a) {
    return a
      ? { name: a.name, code: a.code, group: a.group, desc: a.desc, path: a.path, target: a.target, mode: 'strip', ws: false }
      : { name: '数据管理系统', code: 'DATA_SYS', group: '数据管理', desc: '业务数据的录入、查询与维护', path: '/data', target: 'http://10.0.0.11:8081', mode: 'strip', ws: false };
  }
  function resolve(v) { return typeof v === 'function' ? v(D, X) : v; }
  function valText(v) { return v == null || v === '' ? '—' : String(v); }
  /* 轻提示与确认框：PC 用 Element Plus，手机用 Vant。Vant 的弹层挂到画布上，不会跑到整篇文档上 */
  function toastIn(view, canvas, msg, type) {
    if (Vant && view && view.mobile) {
      return Vant.showToast({ message: msg, teleport: canvas, duration: 1800, type: type === 'success' ? 'success' : (type === 'error' ? 'fail' : 'text') });
    }
    return ElMessage({ message: msg, type: type === 'error' ? 'error' : (type === 'info' ? 'info' : (type || 'success')) });
  }
  function confirmIn(view, canvas, title, msg, okText, danger) {
    if (Vant && view && view.mobile) {
      return Vant.showConfirmDialog({
        title: title, message: msg, teleport: canvas, confirmButtonText: okText || '确定', cancelButtonText: '取消',
        confirmButtonColor: danger ? '#dc2626' : undefined,
        lockScroll: !!FULL                /* 命令式调用的对话框不走组件默认值，要在这里显式关掉（原因见文件末尾"弹层不锁整页"） */
      }).then(function () { return true; }, function () { return false; });
    }
    return ElMessageBox.confirm(msg, title, { confirmButtonText: okText || '确定', cancelButtonText: '取消', type: 'warning' })
      .then(function () { return true; }, function () { return false; });
  }
  /* 状态标签的底色与文字色：与 proto.css 里 .st-* 一致，给 van-tag 用 */
  var TAG_BG = { ok: '#e1f8e8', published: '#e1f8e8', bad: '#ffe3e7', mute: '#eef2f7', info: '#e4e7ff', warn: '#fff1cf', pending: '#fff1cf', soon: '#fff1cf', rolled: '#fff1cf' };
  var TAG_FG = { ok: '#15803d', published: '#15803d', bad: '#be123c', mute: '#475569', info: '#4338ca', warn: '#b45309', pending: '#b45309', soon: '#b45309', rolled: '#b45309' };
  function tagBg(tone) { return TAG_BG[tone] || TAG_BG.mute; }
  function tagFg(tone) { return TAG_FG[tone] || TAG_FG.mute; }

  /* ---------- Nginx 配置片段示例：版本内容与版本对比共用同一份行，标出改动 ---------- */
  function esc(s) { return String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;'); }
  function hlLine(text) {
    if (/^\s*#/.test(text)) return '<span class="c">' + esc(text) + '</span>';
    return esc(text)
      .replace(/^(location|upstream|server)\b/, '<span class="k">$1</span>')
      .replace(/\b(proxy_pass|proxy_set_header|proxy_read_timeout|proxy_send_timeout)\b/g, '<span class="k">$1</span>')
      .replace(/(\b\d+s?\b)/g, '<span class="n">$1</span>')
      .replace(/(\$\w+)/g, '<span class="s">$1</span>');
  }
  /* 每行：[内容, 在版本对比里的标记, 旧版本里的内容]，标记 chg = 修改，new = 新增 */
  var NGX_LINES = [
    ['# ===== UAMP 自动生成的代理片段 · 请勿手工修改', ''],
    ['# 数据管理系统 DATA_SYS', ''],
    ['location /data/ {', ''],
    ['    proxy_pass http://$uamp_target;', ''],
    ['    proxy_set_header Host $host;', ''],
    ['    proxy_set_header X-Real-IP $remote_addr;', ''],
    ['    proxy_set_header X-Forwarded-Proto https;', ''],
    ['    proxy_read_timeout 60s;', ''],
    ['}', ''],
    ['# 质量追溯系统 TRACE_SYS', ''],
    ['location /trace/ {', ''],
    ['    proxy_pass http://$uamp_target;', ''],
    ['    proxy_read_timeout 60s;', ''],
    ['}', ''],
    ['# 质量追溯系统 TRACE_SYS · 附件下载', 'new'],
    ['location /trace-files/ {', 'new'],
    ['    proxy_pass http://$uamp_target;', 'new'],
    ['    proxy_read_timeout 60s;', 'new'],
    ['}', 'new'],
    ['# 任务管理系统 TASK_SYS', ''],
    ['location /task/ {', ''],
    ['    proxy_pass http://$uamp_target;', ''],
    ['    proxy_read_timeout 120s;', 'chg', '    proxy_read_timeout 60s;'],
    ['}', '']
  ];
  /* mode：cur = 当前版本的内容；old = 对比的基准版本（去掉新增的行，修改的行用旧值）；diff = 当前版本并标出新旧 */
  function ngxHtml(mode) {
    return NGX_LINES.filter(function (l) { return mode === 'diff' || l[1] !== 'new'; }).map(function (l) {
      var t = hlLine(mode === 'old' && l[2] ? l[2] : l[0]);
      return mode === 'diff' && l[1] ? '<span class="' + l[1] + '">' + t + '</span>' : t;
    }).join('\n');
  }
  var NGX_CODE = ngxHtml('cur'), NGX_OLD = ngxHtml('old'), NGX_DIFF = ngxHtml('diff');

  /* ---------- 页面规格的公共逻辑：PC 的 pc-page 与手机的 m-page 共用 ---------- */
  var RANGE_LABEL = { 1: '最近 1 小时', 24: '最近 24 小时', 168: '最近 7 天', 720: '最近 30 天' };
  var PageMixin = {
    props: {
      page: { type: String, default: null }, marks: { type: String, default: null },
      open: { type: String, default: null }, rowId: { type: Number, default: 0 },   /* 原型图：默认打开哪个弹层（form / form-edit / detail / code / diff） */
      navOpen: { type: Boolean, default: false }                                     /* 原型图：默认打开导航弹层 */
    },
    data: function () {
      var s = findPage(this.page), q = {}, search = s.search || {};
      if (search.kw) q.kw = '';
      (search.fields || []).forEach(function (f) { q[f.key] = ''; });
      return {
        cid: this.$cid, ngxCode: NGX_CODE, ngxOld: NGX_OLD, ngxDiff: NGX_DIFF, query: q, pageNo: 1, pageSize: 10, overrides: {},
        formOpen: false, editing: null, form: {}, detailOpen: false, detailRow: null,
        sheetOpen: false, sheetRow: null, rangeOpen: false, range: 0,
        refreshing: false, loading: false, limit: 6, scrollEl: null,
        codeOpen: false, codeRow: null, codeDiff: false, diffAgainst: 'v22'
      };
    },
    computed: {
      spec: function () { return findPage(this.page); },
      kw: function () { var s = this.spec.search; return s && s.kw ? s.kw : null; },
      searchItems: function () {
        var s = this.spec.search || {}, out = [];
        if (s.kw) out.push({ key: 'kw', placeholder: s.kw.placeholder });
        /* 下拉筛选：规格里的选项写成 { label, value }（与 Element Plus 一致），Vant 的 DropdownItem 认的是 { text, value }，这里补一份 */
        (s.fields || []).forEach(function (f) {
          out.push(Object.assign({}, f, { options: (resolve(f.options) || []).map(function (o) { return Object.assign({}, o, { text: o.text || o.label }); }) }));
        });
        return out;
      },
      selects: function () { return this.searchItems.filter(function (f) { return f.type === 'select'; }); },
      hasSearch: function () { return this.searchItems.length > 0; },
      rangeRequired: function () { return this.searchItems.some(function (f) { return f.type === 'range' && f.required; }); },
      rangeText: function () { return this.range ? RANGE_LABEL[this.range] : '时间范围：请选择'; },
      rangeActions: function () { return Object.keys(RANGE_LABEL).map(function (k) { return { name: RANGE_LABEL[k], value: Number(k) }; }); },
      /* 英文表头与标签更长：定宽列按英文文字长度放宽（放不下时表格横向滚动，操作列仍固定在右侧） */
      columns: function () {
        var cols = resolve(this.spec.columns) || [];
        if (this.$lang.now !== 'en') return cols;
        return cols.map(function (c) {
          if (!c.width) return c;
          var need = 30 + String(c.label || '').length * 7.6;
          if (c.map) Object.keys(c.map).forEach(function (k) { var t = c.map[k] && c.map[k].text; if (t) need = Math.max(need, 30 + (tr(t) || t).length * 7.6); });
          return need > c.width ? Object.assign({}, c, { width: need }) : c;
        });
      },
      rowActions: function () { return resolve(this.spec.rowActions) || []; },
      actions: function () { return this.rowActions.filter(function (a) { return !a.items; }); },
      moreActs: function () {
        var out = [];
        this.rowActions.forEach(function (a) { if (a.items) out = out.concat(a.items); });
        return out;
      },
      acts: function () { return this.actions.slice(0, 2); },
      toolbar: function () { return resolve(this.spec.toolbar) || []; },
      listTitle: function () { return this.spec.listTitle || this.spec.title; },
      summary: function () { return resolve(this.spec.summary) || []; },
      card: function () { return this.spec.card || {}; },
      emptyText: function () { return '没有符合条件的' + String(this.spec.title || '').replace(/管理|记录$/, ''); },
      formSpec: function () {
        var s = this.spec.form;
        if (!s) return null;
        return { title: s.title, editTitle: s.editTitle, sections: (s.sections || []).map(function (sec) {
          return { title: sec.title, fields: sec.fields.map(function (f) { return Object.assign({}, f, { options: resolve(f.options) || [] }); }) };
        }) };
      },
      formTitle: function () {
        if (!this.formSpec) return '';
        return this.editing ? (this.formSpec.editTitle || this.formSpec.title) : this.formSpec.title;
      },
      detailSpec: function () { return this.spec.detail || null; },
      opsWidth: function () {
        var w = 0;
        this.actions.forEach(function (a) { w += a.label.length * 13 + 22; });
        if (this.moreActs.length) w += 56;
        return Math.max(96, w);
      },
      rows: function () {
        var ov = this.overrides;
        return (resolve(this.spec.rows) || []).filter(function (r) { return !(ov[r.id] && ov[r.id].deleted); })
          .map(function (r) { return ov[r.id] ? Object.assign({}, r, ov[r.id]) : r; });
      },
      filtered: function () {
        var q = this.query, self = this;
        return this.rows.filter(function (r) {
          var kw = (q.kw || '').trim().toLowerCase();
          if (kw && !Object.keys(r).some(function (k) { return typeof r[k] === 'string' && r[k].toLowerCase().indexOf(kw) >= 0; })) return false;
          return self.selects.every(function (f) { return !q[f.key] || String(r[f.key]) === String(q[f.key]); });
        });
      },
      paged: function () {
        var start = (this.pageNo - 1) * this.pageSize;
        return this.filtered.slice(start, start + this.pageSize);
      },
      shown: function () { return this.filtered.slice(0, this.limit); },
      finished: function () { return this.limit >= this.filtered.length; },
      countText: function () { return this.filtered.length ? '共 ' + this.filtered.length + ' 条' : ''; },
      sheetActions: function () {
        var row = this.sheetRow, self = this;
        return this.moreActs.map(function (a) {
          return { name: a.label, key: a.key, color: a.danger ? '#dc2626' : undefined, disabled: row ? self.isDisabled(a, row) : false };
        });
      },
      defaultTime: function () { return [new Date(2000, 0, 1, 0, 0, 0), new Date(2000, 0, 1, 23, 59, 59)]; },
      codeTitle: function () { return (this.codeDiff ? '版本对比' : '版本内容') + ' · ' + (this.codeRow ? this.codeRow.ver : ''); },
      /* 版本对比：左边是被对比的旧版本（可切换），右边是要看的版本，绿色是新增的行，橙色是修改的行 */
      codeLeftMeta: function () {
        if (!this.codeDiff) return this.codeRow ? this.codeRow.time : '';
        var self = this, v = (D.versions || []).filter(function (x) { return x.ver === self.diffAgainst; })[0];
        return v ? v.time : '';
      },
      codeRightMeta: function () { return this.codeDiff ? (this.codeRow ? this.codeRow.time : '') : ''; },
      diffOptions: function () { return (D.versions || []).filter(function (v) { return !v.current; }).map(function (v) { return v.ver; }); }
    },
    watch: {
      filtered: function () {
        var last = Math.max(1, Math.ceil(this.filtered.length / this.pageSize));
        if (this.pageNo > last) this.pageNo = 1;
      }
    },
    methods: {
      noTip: function (c) { return ['app', 'bar', 'spark', 'switch', 'sub', 'user', 'tags'].indexOf(c.type) >= 0; },
      tagOf: function (row) {
        var t = this.card.tag;
        if (!t || row[t.key] == null || row[t.key] === '') return null;
        return t.map[row[t.key]] || null;
      },
      tagBg: tagBg, tagFg: tagFg,
      cellText: function (row, f) {
        if (!f || !f.key) return '';
        var v = f.fmt ? f.fmt(row, D, X) : row[f.key];
        if (f.map) { var t = f.map[v]; return t ? t.text : valText(v); }
        return valText(v);
      },
      initial: function (row) { return String(row.name || row.title || row.username || row.ver || '?').charAt(0); },
      nameOf: function (row) { return row.name || row.title || row.username || row.ver || ''; },
      labelOf: function (key) {
        var hit = null;
        this.rowActions.concat(this.toolbar).forEach(function (a) {
          if (a.key === key) hit = a;
          (a.items || []).forEach(function (it) { if (it.key === key) hit = it; });
        });
        return hit ? hit.label : key;
      },
      isDisabled: function (a, row) { return typeof a.disabled === 'function' ? !!a.disabled(row) : !!a.disabled; },
      setOverride: function (row, k, v) {
        var o = Object.assign({}, this.overrides[row.id]);
        o[k] = v;
        this.overrides[row.id] = o;
      },
      doSearch: function () { this.pageNo = 1; this.limit = 6; },
      reset: function () { var self = this; Object.keys(this.query).forEach(function (k) { self.query[k] = ''; }); this.range = 0; this.doSearch(); },
      sparkH: function (n) { return Math.max(4, Math.min(40, Math.round(n / 1.6))) + 'px'; },
      prettyJson: function (v) { return JSON.stringify(v, null, 2); },
      run: function (key, row) {
        var label = this.labelOf(key), k;
        switch (key) {
          case 'edit': return this.openForm(row);
          case 'delete': return this.remove(row);
          case 'toggle':
            if (!row) return this.$toast('原型示意：' + label);
            k = this.spec.toggleKey || 'active';
            this.setOverride(row, k, !row[k]);
            return this.$toast((row[k] ? '已停用：' : '已启用：') + this.nameOf(row), 'success');
          case 'detail': case 'records': return this.openDetail(row);
          case 'content': return this.openCode(row, false);
          case 'diff': return this.openCode(row, true);
          case 'rollback': return this.rollback(row);
          case 'up': case 'down': return this.$toast('原型示意：' + this.nameOf(row) + (key === 'up' ? ' 上移一位' : ' 下移一位'), 'success');
          case 'check': case 'recheck': return this.$toast('原型示意：已触发健康检查，几秒后刷新结果', 'info');
          default: return this.$toast('原型示意：' + label);
        }
      },
      openForm: function (row) {
        var s = this.formSpec, self = this;
        if (!s) return this.$toast('原型示意：' + (row ? '编辑' : '新增'));
        this.editing = row || null;
        var f = {}, init = row ? (this.spec.formMap ? this.spec.formMap(row) : null) : (this.spec.formInit ? this.spec.formInit() : {});
        s.sections.forEach(function (sec) {
          sec.fields.forEach(function (fd) {
            f[fd.key] = fd.type === 'icon-probe' ? (row ? row.id : 0)
              : (row ? (init && init[fd.key] != null ? init[fd.key] : row[fd.key]) : (init && init[fd.key] != null ? init[fd.key] : fd.value));
            if ((fd.type === 'multiselect' || fd.type === 'perm-tree') && !Array.isArray(f[fd.key])) f[fd.key] = f[fd.key] ? [f[fd.key]] : [];
            if (fd.type === 'number' && typeof f[fd.key] !== 'number') f[fd.key] = Number(f[fd.key] || 0);
            if (f[fd.key] == null) f[fd.key] = fd.type === 'switch' ? false : '';
          });
        });
        this.form = f;
        this.formOpen = true;
      },
      saveForm: function () { this.formOpen = false; this.$toast(this.editing ? '已保存：修改已生效' : '已保存：新增成功', 'success'); },
      remove: function (row) {
        var self = this;
        this.$confirm('删除确认', '确定删除“' + this.nameOf(row) + '”吗？' + (this.spec.deleteHint || ''), '删除', true).then(function (ok) {
          if (!ok) return;
          self.setOverride(row, 'deleted', true);
          self.$toast('已删除（逻辑删除，历史记录仍可追溯）', 'success');
        });
      },
      openDetail: function (row) { this.detailRow = row; this.detailOpen = true; },
      openCode: function (row, diff) { this.codeRow = row; this.codeDiff = diff; this.codeOpen = true; },
      rollback: function (row) {
        this.$confirm('回滚确认', '将把线上配置回滚到 ' + row.ver + '（' + row.time + '）。回滚后立即生效，并记入发布记录。', '回滚', true);
      },
      /* 手机列表 */
      onRefresh: function () { var self = this; setTimeout(function () { self.refreshing = false; }, 700); },
      onLoad: function () { var self = this; setTimeout(function () { self.limit += 6; self.loading = false; }, 400); },
      openSheet: function (row) { this.sheetRow = row; this.sheetOpen = true; },
      pickAction: function (item) { this.sheetOpen = false; this.run(item.key, this.sheetRow); },
      pickRange: function (item) { this.range = item.value; this.rangeOpen = false; this.doSearch(); },
      autoOpen: function () {
        var id = this.rowId;
        var row = this.rows.filter(function (r) { return r.id === id; })[0] || this.rows[0];
        if (this.open === 'form') this.openForm(null);
        else if (this.open === 'form-edit') this.openForm(row);
        else if (this.open === 'detail') this.openDetail(row);
        else if (this.open === 'code') this.openCode(row, false);
        else if (this.open === 'diff') this.openCode(row, true);
      }
    },
    mounted: function () {
      this.scrollEl = this.$refs.scroll || null;
      if (this.open) this.$nextTick(this.autoOpen);
    }
  };

  /* PC 表格单元格：按列的 type 渲染 */
  var PcCell = {
    props: { row: { type: Object, required: true }, col: { type: Object, required: true } },
    computed: {
      v: function () { return this.row[this.col.key]; },
      txt: function () {
        var c = this.col, t;
        if (c.fmt) return c.fmt(this.row, D, X);
        if (c.map) { t = c.map[this.v]; return t ? t.text : valText(this.v); }
        return valText(this.v);
      },
      tag: function () { return this.col.map ? (this.col.map[this.v] || { text: String(this.v), tone: 'mute' }) : null; },
      mainKey: function () { return (this.col.keys && this.col.keys.main) || this.col.key; },
      sub: function () { var k = this.col.keys && this.col.keys.sub; return k ? this.row[k] : ''; },
      initial: function () { return String(this.row[this.mainKey] || '?').charAt(0); },
      pct: function () { return Math.max(0, Math.min(100, Number(this.v) || 0)); },
      barColor: function () { return this.pct > 60 ? '#f59e0b' : '#22c55e'; },
      barText: function () { return this.col.unit === 'latency' ? (this.row.latency || '—') : (this.v + ' ms'); }
    },
    methods: { sparkH: function (n) { return Math.max(4, Math.min(26, Math.round(n / 2))) + 'px'; } },
    template: [
      '<div v-if="col.type === \'app\'" class="app-cell">',
      '  <span class="tile sm app-tile" :class="\'t-\' + (row.tone || \'slate\')"><img v-if="row.ico" :src="row.ico" alt=""><b v-else v-text="initial"></b></span>',
      '  <div class="app-cell-text"><b v-text="row[mainKey]"></b><i v-if="col.keys && col.keys.sub" v-text="sub"></i></div>',
      '</div>',
      '<div v-else-if="col.type === \'user\'" class="app-cell"><span class="avatar-grad" v-text="initial"></span><div class="app-cell-text"><b v-text="row[mainKey]"></b><i v-if="col.keys && col.keys.sub" v-text="sub"></i></div></div>',
      '<div v-else-if="col.type === \'sub\'" class="app-cell-text"><b v-text="row[mainKey]"></b><i v-if="col.keys && col.keys.sub" v-text="sub"></i></div>',
      '<span v-else-if="col.type === \'main\'" class="cell-main" v-text="txt"></span>',
      '<code v-else-if="col.type === \'mono\'" v-text="txt"></code>',
      '<el-tag v-else-if="col.type === \'tag\'" class="st" :class="\'st-\' + tag.tone" effect="plain" size="small" v-text="tag.text" :title="col.tipKey ? (row[col.tipKey] || \'\') : null"></el-tag>',
      '<span v-else-if="col.type === \'tags\'" class="tag-row"><el-tag v-for="t in v" :key="t" size="small" effect="light" round v-text="t"></el-tag></span>',
      '<span v-else-if="col.type === \'bar\'" class="lat"><el-progress :percentage="pct" :stroke-width="6" :show-text="false" :color="barColor"></el-progress><span class="num-inline" v-text="barText"></span></span>',
      '<span v-else-if="col.type === \'spark\'" class="spark"><i v-for="(n, i) in v" :key="i" :class="{ bad: !n }" :style="{ height: sparkH(n) }"></i></span>',
      '<el-switch v-else-if="col.type === \'switch\'" :model-value="!!v" @change="$emit(\'toggle\', row)"></el-switch>',
      '<span v-else class="num-inline" v-text="txt"></span>'
    ].join('\n')
  };

  var PcPage = { template: '#tpl-pc-page', mixins: [PageMixin], methods: { toggle: function (row) { this.run('toggle', row); } } };
  var MPage = {
    template: '#tpl-m-page', mixins: [PageMixin],
    computed: {
      /* 带圈序号（手机图 marks = m）：外壳占 1、2，这里从 3 开始 */
      mk: function () { return this.marks === 'm' ? { search: 3, list: 4, actions: 5 } : {}; }
    }
  };

  /* ---------- 应用图标：自动探测 / 重新探测。PC 与手机同一个组件，按端换控件 ---------- */
  var IconProbe = {
    props: { appId: { type: Number, default: 0 } },
    data: function () {
      var r = X.appIcons && X.appIcons[this.appId];
      return { ico: r ? r.ico : '', src: r ? r.src : 'none', at: r ? r.at : '', auto: r ? !!r.auto : true, probing: false };
    },
    computed: {
      srcText: function () { return { auto: '自动探测', manual: '手动上传', none: '尚未获取' }[this.src]; },
      srcTone: function () { return { auto: 'ok', manual: 'info', none: 'mute' }[this.src]; },
      atText: function () { return this.at ? '探测于 ' + this.at : '应用保存后开始探测'; }
    },
    methods: {
      probe: function () {
        var self = this;
        if (this.probing) return;
        if (!this.appId) return this.$toast('原型示意：应用保存后才能探测图标', 'info');
        this.probing = true;
        setTimeout(function () {
          var had = !!self.ico, manual = self.src === 'manual';
          self.probing = false;
          if (self.appId === 6) return self.$toast('未在该应用的页面里找到图标，可以手工上传', 'error');
          self.ico = FAV.alt;
          self.src = 'auto';
          self.at = '2026-11-26 09:42:10';
          self.$toast(!had ? '探测完成：已获取到应用的图标' : (manual ? '探测完成：已用探测到的图标替换手工上传的图标' : '探测完成：应用换了图标，已自动更新'), 'success');
        }, 1200);
      },
      upload: function () { this.$toast('原型示意：上传图片（自动裁成方形，缩到 96×96 以内）', 'info'); },
      tagBg: tagBg, tagFg: tagFg,
      toggleAuto: function () { this.$toast(this.auto ? '已开启：图标变化时自动更新' : '已关闭：探测到变化后只在列表里提示', 'info'); }
    },
    template: [
      '<div class="icon-probe">',
      '  <span class="tile lg app-tile" :class="{ \'is-empty\': !ico }"><img v-if="ico" :src="ico" alt=""><b v-else>?</b></span>',
      '  <div class="icon-probe-body">',
      '    <b class="icon-probe-title" v-text="ico ? \'已有图标\' : \'还没有图标\'"></b>',
      '    <span class="icon-probe-meta">',
      '      <el-tag v-if="!$view.mobile" class="st" :class="\'st-\' + srcTone" size="small" effect="plain" v-text="srcText"></el-tag>',
      '      <van-tag v-else :color="tagBg(srcTone)" :text-color="tagFg(srcTone)" v-text="srcText"></van-tag>',
      '      <i v-text="atText"></i>',
      '    </span>',
      '    <div v-if="!$view.mobile" class="icon-probe-acts">',
      '      <el-button size="small" icon="Refresh" :loading="probing" @click="probe"><span v-text="ico ? \'重新探测\' : \'自动探测\'"></span></el-button>',
      '      <el-button size="small" icon="Upload" @click="upload">上传图片</el-button>',
      '      <el-checkbox v-model="auto" :disabled="!ico" @change="toggleAuto">图标变化时自动更新</el-checkbox>',
      '    </div>',
      '    <div v-else class="icon-probe-acts">',
      '      <van-button size="small" plain type="primary" icon="replay" :loading="probing" @click="probe"><span v-text="ico ? \'重新探测\' : \'自动探测\'"></span></van-button>',
      '      <van-button size="small" plain icon="photo-o" @click="upload">上传图片</van-button>',
      '      <label class="icon-probe-switch"><span>图标变化时自动更新</span><van-switch v-model="auto" size="20" :disabled="!ico" @change="toggleAuto"></van-switch></label>',
      '    </div>',
      '    <p class="icon-probe-tip">图标从应用的访问页面读取，转存到平台数据库；应用以后改了图标，重新探测就会跟着更新。</p>',
      '  </div>',
      '</div>'
    ].join('\n')
  };

  /* ---------- 表单里的权限点选择（角色编辑）：PC 与手机共用判断逻辑 ---------- */
  var PermMixin = {
    computed: {
      perms: function () { return X.perms || []; },
      permKey: function () {
        var key = null;
        ((this.spec && this.spec.sections) || []).forEach(function (s) { s.fields.forEach(function (f) { if (f.type === 'perm-tree') key = f.key; }); });
        return key;
      }
    },
    methods: {
      codesOf: function (mod) { var out = []; mod.groups.forEach(function (g) { g.items.forEach(function (p) { out.push(p.c); }); }); return out; },
      allOn: function (mod) { var arr = this.form[this.permKey] || []; return this.codesOf(mod).every(function (c) { return arr.indexOf(c) >= 0; }); },
      someOn: function (mod) { var arr = this.form[this.permKey] || []; return this.codesOf(mod).some(function (c) { return arr.indexOf(c) >= 0; }); },
      toggleMod: function (mod, on) { var self = this; this.codesOf(mod).forEach(function (c) { self.togglePerm(null, c, on); }); },
      togglePerm: function (key, code, on) {
        var arr = this.form[this.permKey], i = arr.indexOf(code);
        if (on && i < 0) arr.push(code);
        if (!on && i >= 0) arr.splice(i, 1);
      }
    }
  };

  var FormProps = { open: Boolean, title: String, spec: Object, form: Object, editing: Boolean };
  var PcForm = {
    template: '#tpl-pc-form', mixins: [PermMixin], props: FormProps, emits: ['update:open', 'save'],
    computed: { sections: function () { return (this.spec && this.spec.sections) || []; } },
    methods: { locked: function (f) { return this.editing && !!f.createOnly; } }
  };
  var MForm = {
    template: '#tpl-m-form', mixins: [PermMixin], props: FormProps, emits: ['update:open', 'save'],
    data: function () { return { picker: null, checks: null, dateField: null, dateParts: [], minDate: new Date(2020, 0, 1), maxDate: new Date(2035, 11, 31) }; },
    computed: {
      sections: function () { return (this.spec && this.spec.sections) || []; },
      tall: function () { return this.sections.reduce(function (n, s) { return n + s.fields.length; }, 0) > 5; },
      pickerCols: function () { return this.picker ? this.picker.options.map(function (o) { return o.label; }) : []; },
      canvasSel: function () { return '#' + this.$cid; }
    },
    methods: {
      locked: function (f) { return this.editing && !!f.createOnly; },
      optLabel: function (f, v) { var hit = null; f.options.forEach(function (o) { if (String(o.value) === String(v)) hit = o; }); return hit ? hit.label : (v || ''); },
      selText: function (f) { return this.optLabel(f, this.form[f.key]); },
      dateText: function (f) { return this.form[f.key] || ''; },
      multiText: function (f) { var self = this; return (this.form[f.key] || []).map(function (v) { return self.optLabel(f, v); }).join('、'); },
      openPicker: function (f) { this.picker = f; },
      pick: function (e) { if (this.picker) this.form[this.picker.key] = this.picker.options[e.selectedIndexes[0]].value; this.picker = null; },
      openChecks: function (f) { this.checks = f; },
      toggleCheck: function (v) {
        var arr = this.form[this.checks.key], i = arr.indexOf(v);
        if (i >= 0) arr.splice(i, 1); else arr.push(v);
      },
      openDate: function (f) { this.dateField = f; this.dateParts = String(this.form[f.key] || '2026-12-27 09:00').split(/[- :]/); },
      pickDate: function (e) { if (this.dateField) this.form[this.dateField.key] = e.selectedValues.slice(0, 3).join('-') + ' ' + e.selectedValues.slice(3).join(':'); this.dateField = null; }
    }
  };

  /* ---------- 手机外壳（Vant）：顶部导航栏固定，内容区自己滚动；导航收在左侧弹层里 ---------- */
  var MFrame = {
    template: '#tpl-m-frame',
    props: {
      page: { type: String, default: null }, title: { type: String, default: null }, back: { type: Boolean, default: false },
      marks: { type: String, default: null }, navOpen: { type: Boolean, default: false }
    },
    data: function () { return { nav: this.navOpen }; },
    computed: {
      menu: function () { return MENU; },
      headTitle: function () { return this.title || findPage(this.page).title || ''; },
      /* 带圈序号：m = 菜单按钮、头像；导航弹出后 = 品牌与关闭、语言与待发布、管理员菜单 */
      mk: function () {
        if (this.marks !== 'm') return {};
        return this.nav ? { navp: 1, tools: 2, userp: 3 } : { menu: 1, user: 2 };
      }
    },
    methods: {
      go: function (it) { this.nav = false; this.$toast('原型示意：进入' + it.title); },
      goBack: function () { this.$toast('原型示意：返回上一页'); }
    }
  };

  /* ---------- 门户菜单编辑：PC 与手机共用编辑逻辑 ---------- */
  var MenuEditMixin = {
    data: function () { return { dirty: false, editGroups: [] }; },
    computed: {
      previewGroups: function () {
        return this.editGroups.map(function (g) {
          return { id: g.id, name: g.name, apps: g.apps.filter(function (a) { return a.show && a.inPortal; }) };
        }).filter(function (g) { return g.apps.length; });
      },
      previewApps: function () { return this.previewGroups.reduce(function (n, g) { return n + g.apps.length; }, 0); },
      groupCols: function () { return this.editGroups.map(function (g) { return g.name; }); }
    },
    methods: {
      loadEdit: function () {
        var portal = {};
        D.portalGroups.forEach(function (g) { g.ids.forEach(function (id) { portal[id] = true; }); });
        this.editGroups = X.groups.slice().sort(function (a, b) { return a.sort - b.sort; }).map(function (g) {
          return { id: g.id, name: g.name, ico: g.ico, apps: D.apps.filter(function (a) { return a.group === g.name; }).map(function (a) {
            return { id: a.id, name: a.name, code: a.code, path: a.path, desc: a.desc, tone: a.tone, ico: X.appIcons[a.id].ico, show: true, inPortal: !!portal[a.id], groupId: g.id, groupName: g.name };
          }) };
        });
        this.dirty = false;
      },
      moveGroup: function (gi, dir) {
        var g = this.editGroups, j = gi + dir, t;
        if (j < 0 || j >= g.length) return;
        t = g[gi];
        g.splice(gi, 1);
        g.splice(j, 0, t);
        this.dirty = true;
      },
      moveApp: function (gi, ai, dir) {
        var apps = this.editGroups[gi].apps, j = ai + dir, a;
        if (j < 0 || j >= apps.length) return;
        a = apps.splice(ai, 1)[0];
        apps.splice(j, 0, a);
        this.dirty = true;
      },
      moveToGroup: function (a) {
        this.editGroups.forEach(function (g) {
          var i = g.apps.indexOf(a);
          if (i >= 0) g.apps.splice(i, 1);
          if (g.id === a.groupId) { g.apps.push(a); a.groupName = g.name; }
        });
        this.dirty = true;
      },
      resetEdit: function () { this.loadEdit(); this.$toast('已撤销未保存的修改', 'info'); },
      saveEdit: function () { this.dirty = false; this.$toast('已保存：门户菜单已更新', 'success'); }
    },
    mounted: function () { this.loadEdit(); }
  };
  var PcMenu = {
    template: '#tpl-pc-menu', mixins: [MenuEditMixin],
    methods: { save: function () { this.saveEdit(); }, resetEdit: function () { this.resetEdit(); } }
  };
  var MMenu = {
    template: '#tpl-m-menu', mixins: [MenuEditMixin], props: { navOpen: Boolean },
    data: function () { return { moving: null, scrollEl: null }; },
    computed: { canvasSel: function () { return '#' + this.$cid; } },
    methods: {
      openMove: function (a) { this.moving = a; },
      doMove: function (e) { var g = this.editGroups[e.selectedIndexes[0]]; if (this.moving && g) { this.moving.groupId = g.id; this.moveToGroup(this.moving); } this.moving = null; },
      save: function () { this.saveEdit(); }, resetEdit: function () { this.resetEdit(); }
    },
    mounted: function () { this.loadEdit(); this.scrollEl = this.$refs.scroll || null; }
  };

  /* ---------- 系统参数：PC 与手机共用编辑逻辑 ---------- */
  var ConfigMixin = {
    data: function () { return { current: 'platform', draft: {}, changed: {}, opened: 'platform', editing: null, editVal: '', scrollEl: null }; },
    computed: {
      groups: function () { return X.configs || []; },
      group: function () { var k = this.current; return this.groups.filter(function (g) { return g.key === k; })[0] || this.groups[0]; },
      changedKeys: function () { var self = this; return Object.keys(this.changed).filter(function (k) { return self.changed[k]; }); },
      canvasSel: function () { return '#' + this.$cid; }
    },
    methods: {
      loadDraft: function () {
        var d = {};
        this.groups.forEach(function (g) { g.items.forEach(function (it) { d[it.key] = it.value; }); });
        this.draft = d;
      },
      original: function (key) {
        var hit = '';
        this.groups.forEach(function (g) { g.items.forEach(function (it) { if (it.key === key) hit = it.value; }); });
        return hit;
      },
      isChanged: function (key) { return this.draft[key] !== this.original(key); },
      mark: function (key) { this.changed[key] = this.isChanged(key); },
      discard: function () { this.loadDraft(); this.changed = {}; this.$toast('已放弃未保存的修改', 'info'); },
      save: function () {
        var n = this.changedKeys.length, self = this;
        this.groups.forEach(function (g) { g.items.forEach(function (it) { if (self.changed[it.key]) it.value = self.draft[it.key]; }); });
        this.changed = {};
        this.$toast('已保存 ' + n + ' 项参数，缓存已刷新', 'success');
      },
      edit: function (row) { this.editing = row; this.editVal = this.draft[row.key]; },
      onEditClose: function (action, done) {
        if (action === 'confirm' && this.editing) { this.draft[this.editing.key] = this.editVal.trim(); this.mark(this.editing.key); }
        this.editing = null;
        done();
      }
    },
    mounted: function () { this.loadDraft(); this.scrollEl = this.$refs.scroll || null; }
  };
  var PcConfig = { template: '#tpl-pc-config', mixins: [ConfigMixin] };
  var MConfig = { template: '#tpl-m-config', mixins: [ConfigMixin], props: { navOpen: Boolean } };

  /* ---------- Nginx 服务状态 ---------- */
  var NgxMixin = {
    data: function () { return { lines: 50, scrollEl: null }; },
    computed: {
      ngx: function () { return X.ngx; },
      shownLog: function () { return X.ngx.errlog.slice(-Math.min(this.lines, 1000)); }
    },
    methods: { level: function (l) { var m = /\[(\w+)\]/.exec(l); return m ? m[1] : 'info'; } },
    mounted: function () { this.scrollEl = this.$refs.scroll || null; }
  };
  var PcNgx = { template: '#tpl-pc-ngx', mixins: [NgxMixin] };
  var MNgx = { template: '#tpl-m-ngx', mixins: [NgxMixin], props: { navOpen: Boolean } };

  /* ---------- 工作台（手机） ---------- */
  var MDashboard = {
    template: '#tpl-m-dashboard', props: { navOpen: Boolean },
    data: function () {
      return {
        scrollEl: null,
        stats: [
          { key: 'apps', label: '应用总数', value: 6, tone: 'indigo', vicon: 'apps-o', note: '启用 5' },
          { key: 'on', label: '启用中', value: 5, tone: 'cyan', vicon: 'passed', note: '停用 1' },
          { key: 'bad', label: '异常应用', value: 1, tone: 'rose', vicon: 'warning-o', note: '需要处理' },
          { key: 'codes', label: '正常授权码', value: 9, tone: 'violet', vicon: 'lock', note: '共 13 个' },
          { key: 'soon', label: '7 天内过期', value: 2, tone: 'amber', vicon: 'clock-o', note: '全部授权码' },
          { key: 'ngx', label: '待发布变更', value: 2, tone: 'teal', vicon: 'upgrade', note: '需要发布' }
        ],
        quick: [
          { icon: 'plus', text: '新增应用' }, { icon: 'lock', text: '生成授权码' },
          { icon: 'upgrade', text: '发布配置' }, { icon: 'replay', text: '查看日志' }
        ]
      };
    },
    computed: {
      healthRows: function () {
        return D.apps.filter(function (a) { return a.enabled; })
          .sort(function (a, b) { return (a.health === 'bad' ? 0 : 1) - (b.health === 'bad' ? 0 : 1); })
          .map(function (a) { return Object.assign({}, a, { ico: X.appIcons[a.id].ico }); });
      }
    },
    methods: { go: function (name) { this.$toast('原型示意：进入' + name); } },
    mounted: function () { this.scrollEl = this.$refs.scroll; }
  };

  /* ---------- 授权权限分配（手机） ---------- */
  var MAssign = {
    template: '#tpl-m-assign', props: { navOpen: Boolean },
    data: function () { return { mode: 'code', current: 'c1', checked: ['a1', 'a2'], pickOpen: false, kw: '' }; },
    computed: {
      modeOptions: function () { return [{ text: '按授权码', value: 'code' }, { text: '按应用', value: 'app' }]; },
      leftList: function () {
        var kw = this.kw.trim().toLowerCase();
        var rows = this.mode === 'code'
          ? D.codes.slice(0, 6).map(function (c) { return { id: 'c' + c.id, name: c.name, sub: c.mask }; })
          : D.apps.map(function (a) { return { id: 'a' + a.id, name: a.name, sub: a.path }; });
        return kw ? rows.filter(function (r) { return (r.name + r.sub).toLowerCase().indexOf(kw) >= 0; }) : rows;
      },
      tree: function () {
        var src = this.mode === 'code' ? D.treeApps : D.treeCodes;
        var out = [];
        src.forEach(function (g) { out = out.concat(g.children); });
        return out.map(function (n) { return Object.assign({}, n); });
      },
      currentRow: function () { var id = this.current, hit = null; this.leftList.forEach(function (r) { if (r.id === id) hit = r; }); return hit; },
      currentName: function () { return this.currentRow ? this.currentRow.name : ''; },
      currentSub: function () { return this.currentRow ? this.currentRow.sub : ''; }
    },
    watch: {
      mode: function () { this.current = this.mode === 'code' ? 'c1' : 'a1'; this.checked = this.mode === 'code' ? ['a1', 'a2'] : ['c1', 'c2']; this.kw = ''; }
    },
    methods: {
      toggle: function (id) { var i = this.checked.indexOf(id); if (i >= 0) this.checked.splice(i, 1); else this.checked.push(id); },
      pick: function (r) { this.current = r.id; this.pickOpen = false; },
      save: function () { this.$toast('原型示意：授权已更新，在线会话下次请求即按新权限判断', 'success'); }
    }
  };

  /* ---------- Nginx 配置管理（手机） ---------- */
  var MNginx = {
    template: '#tpl-m-nginx',
    props: { publishOpen: { type: Boolean, default: false }, navOpen: Boolean },
    data: function () { return { publish: this.publishOpen, ack: false, ngxDiff: NGX_DIFF, scrollEl: null }; },
    methods: {
      openPublish: function () { this.ack = false; this.publish = true; },
      reload: function () { this.$confirm('重载配置', '重载当前生效的配置 v23，不改变配置文件。确定继续吗？', '重载'); },
      doPublish: function () { this.publish = false; this.$toast('原型示意：校验 → 发布 → 验证，完成后以通知报告结果', 'success'); }
    },
    mounted: function () { this.scrollEl = this.$refs.scroll || null; }
  };

  /* ---------- 错误页 ---------- */
  var PcError = { template: '#tpl-pc-error', props: { code: { type: Number, default: 404 } } };
  var MError = { template: '#tpl-m-error', props: { code: { type: Number, default: 404 } } };

  /* ---------- 手机：门户与登录 ---------- */
  var MVerify = {
    template: '#tpl-m-verify', props: { marks: { type: String, default: null } },
    data: function () { return { code: 'UAMP-ABCDE-FGHIJ-KLMNP', loading: false, err: '' }; },
    computed: { mk: function () { return this.marks === 'm' ? { hero: 1, form: 2, beian: 3 } : {}; } },
    methods: {
      submit: function () {
        var self = this;
        if (this.loading) return;
        this.err = '';
        this.loading = true;
        setTimeout(function () { self.loading = false; self.err = '授权码已过期，请联系管理员延期'; }, 900);
      }
    }
  };
  var MLogin = {
    template: '#tpl-m-login',
    data: function () { return { user: 'admin', pwd: '', loading: false, err: '' }; },
    methods: {
      doLogin: function () {
        var self = this;
        if (this.loading) return;
        this.loading = true;
        setTimeout(function () { self.loading = false; self.err = '用户名或密码错误，还可尝试 4 次'; }, 700);
      }
    }
  };
  var MPortal = {
    template: '#tpl-m-portal',
    props: { sheetOpen: { type: Boolean, default: false }, marks: { type: String, default: null } },
    data: function () { return { sheet: this.sheetOpen, q: '', scrollEl: null }; },
    computed: {
      mk: function () { return this.marks === 'm' && !this.sheet ? { top: 1, admin: 2, search: 3, cards: 4, beian: 5 } : {}; },
      groups: function () {
        var kw = this.q.trim().toLowerCase();
        return D.portalGroups.map(function (g) {
          return { name: g.name, tone: g.tone, apps: g.ids.map(function (id) {
            var a = D.apps.filter(function (x) { return x.id === id; })[0];
            return Object.assign({}, a, { ico: X.appIcons[a.id].ico });
          }) };
        }).map(function (g) {
          return Object.assign({}, g, { apps: g.apps.filter(function (a) { return !kw || a.name.toLowerCase().indexOf(kw) >= 0 || a.desc.indexOf(kw) >= 0; }) });
        }).filter(function (g) { return g.apps.length; });
      },
      appCount: function () { return this.groups.reduce(function (n, g) { return n + g.apps.length; }, 0); }
    },
    methods: {
      goAdmin: function () { this.$toast('原型示意：在新标签页打开管理后台登录页', 'info'); },
      logout: function () {
        var self = this;
        this.$confirm('退出登录', '退出后需要重新输入授权码才能进入，确定退出吗？', '退出', true).then(function (ok) { if (ok) self.sheet = false; });
      }
    },
    mounted: function () { this.scrollEl = this.$refs.scroll; }
  };

  /* ---------- 根组件：按画布宽度选择 PC 或手机实现 ---------- */
  var FRAMELESS = ['portal-verify-pc', 'portal-home-pc', 'admin-login-pc'];          /* 这些页面不套后台外壳 */
  var PageRoot = {
    inheritAttrs: false,
    props: { page: { type: String, required: true }, marks: { type: String, default: null } },
    computed: {
      spec: function () { return findPage(this.page); },
      pcView: function () { return this.spec.pc || 'pc-page'; },
      mView: function () { return this.spec.m || 'm-page'; },
      framed: function () { return FRAMELESS.indexOf(this.pcView) < 0; },
      pass: function () { return Object.assign({ page: this.page, marks: this.marks }, this.$attrs); },
      crumbs: function () {
        var out = [], self = this;
        if (this.page === 'error') return out;                                          /* 403 / 404 在外壳里显示，面包屑留空 */
        MENU.forEach(function (g) { g.items.forEach(function (it) { if (it.key === self.page) { out.push(g.title); out.push(it.title); } }); });
        return out;
      }
    },
    template: [
      '<div class="pg" :class="{ \'pg-fit\': framed }">',
      '  <component v-if="$view.mobile" :is="mView" v-bind="pass"></component>',
      '  <admin-frame v-else-if="framed" :active="page" :marks="marks">',
      '    <template #crumb><el-breadcrumb-item v-for="(c, i) in crumbs" :key="i"><span v-text="c"></span></el-breadcrumb-item></template>',
      '    <component :is="pcView" v-bind="pass"></component>',
      '  </admin-frame>',
      '  <component v-else :is="pcView" v-bind="pass"></component>',
      '</div>'
    ].join('\n')
  };

  /* 原来手写的 PC 页面登记成组件，由 PageRoot 选用 */
  var PC_LEGACY = {
    'portal-verify-pc': SCREENS['portal-verify'], 'portal-home-pc': SCREENS['portal-home'], 'admin-login-pc': SCREENS['admin-login'],
    'dashboard-page': PARTS['dashboard-page'], 'app-list-page': PARTS['app-list-page'], 'auth-code-page': PARTS['auth-code-page'],
    'assign-page': PARTS['assign-page'], 'nginx-page': PARTS['nginx-page']
  };
  /* 回到顶部按钮里的图标，两端共用这一个：箭头从一条短底线上方升起（从页面底部回到顶部）。
     自己画，不用两套组件库各自的图标；用法是放进 el-backtop / van-back-top 的默认插槽，样式见 proto.css */
  var BackTopIcon = {
    template: '<svg class="back-top-ico" viewBox="0 0 24 24" aria-hidden="true" focusable="false">' +
      '<path d="M12 16.4V5.6"/><path d="M7.2 10.2 12 5.4l4.8 4.8"/><path class="base" d="M7 19.6h10"/></svg>'
  };
  var NEW_PARTS = {
    'back-top-icon': BackTopIcon,
    'pc-page': PcPage, 'm-page': MPage, 'pc-cell': PcCell, 'pc-form': PcForm, 'm-form': MForm, 'm-frame': MFrame, 'icon-probe': IconProbe,
    'pc-menu': PcMenu, 'm-menu': MMenu, 'pc-config': PcConfig, 'm-config': MConfig, 'pc-ngx': PcNgx, 'm-ngx': MNgx,
    'm-dashboard': MDashboard, 'm-assign': MAssign, 'm-nginx': MNginx, 'pc-error': PcError, 'm-error': MError,
    'm-verify': MVerify, 'm-login': MLogin, 'm-portal': MPortal
  };
  SCREENS.page = PageRoot;

  /* ---------- 手机原型图 ----------
     文档里写成 <figure class="proto-fig phone" data-url="地址栏文字">，里面照常放 .proto-scroll 与 .proto。
     这里给画布包一层手机机身：状态栏、地址栏、Home 条。屏幕宽 390px，画布按宽度落在"手机"断点上，
     画布按宽度落到"手机"一档，PageRoot 渲染的就是 Vant 版的页面。 */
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

  /* ---------- 弹层不锁整页（只在文档模式下） ----------
     Element Plus 与 Vant 打开对话框、抽屉、底部面板时，默认给 <body> 加 overflow:hidden，让弹层后面的页面不能滚动。
     真实项目里页面本身就是一屏高，这样是对的；但原型文档里同时有好几张图默认就开着弹层，照默认做会把整篇文档锁住、滚不动。
     所以把两套组件库里所有带 lockScroll 开关的组件，默认值改成不锁（改的是组件定义上的默认值，模板里不用逐个写；
     命令式调用的 Vant.showConfirmDialog 不走组件默认值，在调用处显式关掉）。
     "新标签页打开"的整页视图按真实项目的行为来，不改。 */
  var FULL = new URLSearchParams(location.search).get('full');
  if (!FULL) [EP, Vant].forEach(function (lib) {
    Object.keys(lib || {}).forEach(function (k) {
      var c = lib[k];
      if (c && c.props && 'lockScroll' in c.props) c.props.lockScroll = { type: Boolean, default: false };   /* 换成新的定义对象，不去改组件库之间共用的那个 */
    });
  });

  /* ---------- 挂载 ---------- */
  var BP_MOBILE = 768, BP_COMPACT = 960, canvasSeq = 0;   /* 与 proto.css "十三" 里的断点一致：< 768 手机，768–959 平板 / 小窗口，≥ 960 桌面 */
  document.querySelectorAll('[data-proto]').forEach(function (el) {
    var name = el.getAttribute('data-proto');
    var options = SCREENS[name];
    if (!options) { console.error('[proto] 没有登记的原型：' + name); return; }

    var props = {};
    var raw = el.getAttribute('data-props');
    if (raw) {
      try { props = JSON.parse(raw); } catch (e) { console.error('[proto] data-props 不是合法 JSON：' + name); }
    }

    /* 视图状态：按画布宽度判断是不是手机 / 要不要收起导航。$view.mobile 决定 PageRoot 渲染哪一套实现（手机 = Vant），
       $view.compact 收起左侧导航（平板）；纯排布的变化由 proto.css 里的容器查询完成，两边用同一组断点。 */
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

    /* 每张画布一个 id：回到顶部的 target 是选择器，要能在整篇文档里唯一找到这张画布里的滚动容器 */
    var cid = el.id || (el.id = 'proto-' + (++canvasSeq));

    var app = Vue.createApp(wrap);
    app.use(EP, { locale: zhCn });
    if (Vant) { app.use(Vant); vantLang(); }
    Object.keys(Icons).forEach(function (k) { app.component(k, Icons[k]); });
    Object.keys(PARTS).forEach(function (k) { app.component(k, PARTS[k]); });
    Object.keys(NEW_PARTS).forEach(function (k) { app.component(k, NEW_PARTS[k]); });
    Object.keys(PC_LEGACY).forEach(function (k) { app.component(k, PC_LEGACY[k]); });
    app.mixin(MarkMixin);
    app.config.globalProperties.$d = D;
    app.config.globalProperties.$lang = LANG;
    app.config.globalProperties.$setLang = setLang;
    app.config.globalProperties.$tt = sampleText;
    app.config.globalProperties.$view = view;
    app.config.globalProperties.$cid = cid;
    app.config.globalProperties.$ico = appIco;
    app.config.globalProperties.$toast = function (msg, type) { return toastIn(view, el, msg, type); };
    app.config.globalProperties.$confirm = function (title, msg, okText, danger) { return confirmIn(view, el, title, msg, okText, danger); };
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
  var full = FULL;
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

  /* ---------- 文档模式下的滚轮 ----------
     图里的页面固定为一屏高、内容区自己滚动，而图又几乎铺满正文：滚轮落在图上会被图里的内容区"吃掉"，读文档时滚轮就滚不动页面。
     所以文档模式下（不是"新标签页打开"）定一条规则：
       · 没点过的图：滚轮滚动整篇文档，不滚动图里的内容；
       · 点过的图（画布或它里面的控件获得了焦点）：滚轮照常滚动图里的内容，滚到头以后带动整篇文档。
     画布因此可以聚焦（tabindex="-1"）。触屏、拖动滚动条、键盘滚动不受影响。 */
  if (!FULL) {
    document.querySelectorAll('.proto').forEach(function (el) { el.setAttribute('tabindex', '-1'); });
    document.addEventListener('wheel', function (e) {
      if (e.ctrlKey || Math.abs(e.deltaX) > Math.abs(e.deltaY)) return;     /* 触控板的捏合缩放、横向滚动不拦 */
      var canvas = e.target.closest && e.target.closest('.proto');
      if (!canvas || canvas.contains(document.activeElement)) return;
      e.preventDefault();
      var unit = e.deltaMode === 1 ? 20 : e.deltaMode === 2 ? window.innerHeight : 1;     /* 以行、以页为单位的滚轮换算成像素 */
      window.scrollBy(0, e.deltaY * unit);
    }, { passive: false, capture: true });

    /* 默认打开着的抽屉、对话框会把焦点自动移进去（Element Plus 的焦点圈）。文档刚加载时这可不是用户点的，
       把焦点交还文档：否则按空格滚动的是那个抽屉，整篇文档不动 */
    setTimeout(function () {
      var a = document.activeElement;
      if (a && a.closest && a.closest('.proto')) a.blur();
    }, 0);
  }

  document.addEventListener('click', function (e) {
    var btn = e.target.closest && e.target.closest('.proto-open');
    if (!btn) return;
    var file = location.pathname.split('/').pop() || 'ui-prototype.html';
    window.open(file + '?full=' + btn.getAttribute('data-full'), '_blank');
  });
})();
