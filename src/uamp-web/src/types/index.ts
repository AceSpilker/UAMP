// 门户与后台共用一份类型文件，字段与接口契约（/tmp/uamp-contract.md、API 文档）一致。
// 时间一律是北京时间字符串 YYYY-MM-DD HH:mm:ss 或 null；"不限"用 0；可空字段输出 null。

/* ---------- 通用 ---------- */

/** 后端统一响应体：code 为业务错误码，0 表示成功 */
export interface ApiResult<T> {
  code: number
  message: string
  data: T
}

/** 分页请求参数（page_size ≤ 100） */
export interface PageQuery {
  page: number
  page_size: number
}

/** 分页响应：请求层解包后直接得到这一层 */
export interface PageData<T> {
  list: T[]
  total: number
  page: number
  page_size: number
}

/** 参数校验失败（10001）时的字段级错误 */
export interface FieldError {
  field: string
  message: string
}

/** 业务错误附加的数据：不同错误码带不同的键，下面列出文档里写明的几种 */
export interface ApiErrorData {
  /** 附加说明 */
  detail?: string
  /** 服务器内部错误（10005）的追踪号 */
  trace_id?: string
  /** 参数错误的字段级错误 */
  errors?: FieldError[]
  /** Nginx 语法校验失败（30007）的 emerg 行 */
  output?: string
  /** 发布 / 回滚失败时的分步结果 */
  steps?: Step[]
  /** 规则冲突（30003）时冲突的规则 */
  conflicts?: Conflict[]
}

/** 可以为空的 Beijing 时间字符串 */
export type TimeString = string | null

/* ---------- 平台公开信息 ---------- */

export type LocaleCode = 'zh-CN' | 'en-US'

export interface PlatformInfo {
  name: string // 中文名称
  name_en: string // 英文名称，为空时两种语言都显示 name
  logo: string // 平台 Logo 地址，空 = 显示首字母图标
  default_locale: LocaleCode
  icp_number: string // ICP 备案号，空 = 页脚不显示这一项
  icp_link: string // 工信部备案系统地址
  police_record_number: string // 公安备案号，空 = 页脚不显示这一项
  police_record_url: string // 公安备案系统查询地址
}

/* ---------- 登录类页面（授权验证页、后台登录页）的品牌区 ---------- */

/** 一个卖点：标题 + 一句说明 */
export interface AuthFeature {
  title: string
  desc: string
}

/* ---------- 门户 ---------- */

export interface PortalSession {
  name: string // 授权码名称
  logged_in_at: string // 登录时间
  expires_at: string // 过期时间（随活动自动顺延）
  last_seen_at: string
  duration_minutes: number // 会话时长（分钟），登录时取自授权码
  ip: string
  device: string
  app_count: number
}

export interface PortalApp {
  code: string
  name: string
  icon: string // 图标：data URL 形式的 base64 图片，空 = 显示首字母
  description: string
  url: string // 统一访问地址，如 /data/
}

export interface PortalMenuGroup {
  code: string
  name: string
  icon: string
  apps: PortalApp[] // 没有应用的分组不返回
}

export interface PortalMenu {
  groups: PortalMenuGroup[]
}

export interface PortalVerifyResult {
  redirect: string // 回跳地址经服务端校验；不带 redirect 时为 /portal
  session: PortalSession
}

export interface PortalRenewResult {
  expires_at: string
  duration_minutes: number
}

/* ---------- 管理员认证 ---------- */

export interface AdminProfile {
  id: number
  username: string
  display_name: string
  is_superuser: boolean
  permissions: string[] // 权限点，如 app:application:list；超级管理员返回全部
  menus: string[] // 页面键，如 app.list；与路由表 meta.key 对应
}

export interface LoginPayload {
  username: string
  password: string
}

export interface ChangePasswordPayload {
  old_password: string
  new_password: string // 至少 10 位且包含字母与数字
}

/* ---------- 应用与分组 ---------- */

export type IconSource = 'auto' | 'manual' | ''
export type IconStatus = 'ok' | 'unchanged' | 'not_found' | 'invalid' | 'unreachable'
export type HealthStatus = 'unknown' | 'checking' | 'healthy' | 'unhealthy'
export type ConfigStatus = 'pending' | 'published' | 'conflict' | 'disabled'
export type PathMode = 'keep' | 'strip'
export type HostHeaderMode = 'platform' | 'upstream'
export type TargetScheme = 'http' | 'https'

export interface ExtraHeader {
  name: string
  value: string
}

/** 应用上的主代理规则输入：新增应用时随应用一起创建 */
export interface RuleInput {
  access_path: string
  target_scheme: TargetScheme
  target_host: string
  target_port: number
  target_path?: string | null
  path_mode?: PathMode // 默认 strip
}

/** 应用上的健康摘要 */
export interface AppHealthSummary {
  status: HealthStatus
  last_check_at: TimeString
  last_http_status: number | null
  last_latency_ms: number | null
  last_error: string | null
  failed_count: number
}

export interface Application {
  id: number
  code: string
  name: string
  icon: string // 图标：data URL 形式的 base64 图片，空 = 显示首字母
  icon_source: IconSource
  icon_source_url: string | null
  icon_hash: string | null
  icon_checked_at: TimeString
  icon_status: IconStatus | null
  icon_error: string | null
  icon_auto_refresh: boolean
  description: string
  group_id: number | null
  group_name: string | null
  sort: number
  is_active: boolean
  show_in_portal: boolean
  health_enabled: boolean
  health_path: string
  // 来自主规则；没有主规则时全部为 null
  access_path: string | null
  target_scheme: TargetScheme | null
  target_host: string | null
  target_port: number | null
  target_path: string | null
  path_mode: PathMode | null
  config_status: ConfigStatus | null // 取主规则
  health: AppHealthSummary
  created_by: string
  created_at: string
  updated_at: string
}

export interface AppDetail extends Application {
  rules: ProxyRule[] // 该应用的全部规则
}

export interface AppInput {
  code: string // 创建后不可修改
  name: string
  group_id?: number | null
  description?: string
  show_in_portal?: boolean
  icon_auto_refresh?: boolean
  health_enabled?: boolean
  health_path?: string
  rule: RuleInput
}

export interface AppListQuery {
  keyword?: string
  group_id?: number | '' // 名称 / 编码 / 访问路径
  is_active?: boolean | ''
  health_status?: HealthStatus | ''
  config_status?: ConfigStatus | ''
  ordering?: string
}

export interface Precheck {
  reachable: boolean
  status_code: number | null
  latency_ms: number | null
  error: string | null
}

/** 新增 / 更新应用的返回：应用 + 预检结果（预检仅为提示，不阻止保存） */
export interface AppSaveResult extends Application {
  precheck?: Precheck
}

export interface CheckHealthResult {
  status: HealthStatus
  http_status: number | null
  latency_ms: number | null
  error: string | null
  checked_at: string
}

export interface IconProbeResult {
  status: IconStatus
  icon: string
  icon_source: IconSource
  icon_source_url: string | null
  icon_hash: string | null
  icon_checked_at: TimeString
  icon_error: string | null
}

export interface IconUploadResult {
  icon: string
  icon_source: IconSource
  icon_hash: string | null
  icon_checked_at: TimeString
  icon_status: IconStatus | null
  icon_error: string | null
}

export interface AppGroup {
  id: number
  code: string
  name: string
  icon: string
  description: string
  sort: number
  is_active: boolean
  is_builtin: boolean // 内置分组不可删除
  app_count: number
  created_by: number
  /** 创建人显示名（系统创建或查不到时为 null，列上显示 —） */
  created_by_name: string | null
  created_at: string
  updated_at: string
}

export interface AppGroupInput {
  code: string // 创建后不可修改
  name: string
  icon?: string
  description?: string
  sort?: number
  is_active?: boolean
}

export interface GroupSortInput {
  orders: {id: number; sort: number}[]
}

export interface MenuApp {
  id: number
  code: string
  name: string
  icon: string
  sort: number
  show_in_portal: boolean
  is_active: boolean
  group_id: number | null
}

export interface MenuGroup {
  id: number
  code: string
  name: string
  icon: string
  sort: number
  is_active: boolean
  apps: MenuApp[]
}

/** 门户菜单配置：分组到应用的树，含未分组的应用 */
export interface PortalMenuConfig {
  groups: MenuGroup[]
  ungrouped: MenuApp[]
}

export interface PortalMenuSaveInput {
  groups: {id: number; sort: number}[]
  apps: {id: number; sort: number; show_in_portal: boolean; group_id: number | null}[]
}

/* ---------- 授权码 ---------- */

export type AuthCodeKind = 'generated' | 'custom'
/** 实时计算后的状态，顺序：disabled → expired → exhausted → pending → not_started → active */
export type AuthCodeStatus =
  'pending' | 'active' | 'disabled' | 'expired' | 'exhausted' | 'not_started'

export interface AuthCodeInput {
  kind?: AuthCodeKind // generated（默认）时可带 prefix、count；custom 时必带 code
  name: string
  remark?: string | null
  prefix?: string
  code?: string // 管理员录入的明文（仅 custom）
  count?: number // 默认 1，最大 100
  start_at?: TimeString
  expire_at?: TimeString // 空 = 不限
  max_usage?: number // 0 = 不限
  max_concurrent_sessions?: number // 0 = 不限
  session_duration_minutes?: number
  app_ids?: number[]
  enable_now?: boolean
}

/** 编辑授权码可改的字段（授权码明文本身不可改，需用重新签发） */
export type AuthCodeUpdateInput = Omit<
  AuthCodeInput,
  'kind' | 'prefix' | 'code' | 'count' | 'app_ids' | 'enable_now'
>

export interface AuthCodeAppRef {
  id: number
  code: string
  name: string
}

export interface AuthCode {
  id: number
  name: string
  remark: string | null
  kind: AuthCodeKind
  code_hint: string // 掩码，如 ABCDE-*****、ABCD-****
  prefix: string | null
  status: AuthCodeStatus
  start_at: TimeString
  expire_at: TimeString
  max_usage: number
  usage_count: number
  max_concurrent_sessions: number
  session_duration_minutes: number
  online_sessions: number
  app_count: number
  apps: AuthCodeAppRef[]
  created_by: string
  created_at: string
  updated_at: string
}

export interface AuthCodeListQuery {
  keyword?: string // 名称 / 掩码
  status?: AuthCodeStatus | ''
  start_time?: string
  end_time?: string
  ordering?: string
}

/** 生成 / 批量重新签发的结果：code 明文仅此一次 */
export interface AuthCodesGenerated {
  codes: {id: number; code: string}[]
  count: number
}

export type AuthCodeReissueInput = {kind: 'generated'} | {kind: 'custom'; code: string}

export interface AuthCodesReissueInput {
  ids: number[]
  kind: 'generated' // 批量重新签发只限系统生成
}

export interface AuthCodeReissued {
  id: number
  code: string // 新明文，仅此一次
  kind: AuthCodeKind
  code_hint: string
}

export type SessionStatus = 'active' | 'ended' | 'revoked' | 'expired'
export type SessionEndReason =
  | 'LOGOUT'
  | 'EXPIRED'
  | 'CODE_DISABLED'
  | 'CODE_EXPIRED'
  | 'CODE_REISSUED'
  | 'CODE_DELETED'
  | 'REVOKED_BY_ADMIN'

export interface SessionInfo {
  id: string
  status: SessionStatus
  ip: string
  device: string
  user_agent: string
  duration_minutes: number
  created_at: string
  last_seen_at: TimeString
  expires_at: TimeString
  ended_at: TimeString
  end_reason: SessionEndReason | null
}

export interface SessionListQuery {
  status?: SessionStatus | 'all' // 默认 active
}

export interface AuthCodeApplications {
  app_ids: number[]
  online_sessions: number
}

export interface AuthCodeAssignResult {
  affected_sessions: number
  added: string[] // 应用编码
  removed: string[]
}

/* ---------- 授权使用记录 ---------- */

export type AuthUsageResult = 'success' | 'failed'

export interface AuthUsage {
  id: number
  created_at: string
  code_id: number | null
  code_name: string
  code_hint: string
  result: AuthUsageResult
  reason: number | null // 失败时的业务错误码，如 20001
  ip: string
  user_agent: string
  device: string
  session_id: string | null
  session_started_at: TimeString
  session_ended_at: TimeString
}

export interface AuthUsageQuery {
  start_time?: string
  end_time?: string
  result?: AuthUsageResult | ''
  reason?: number | ''
  code_id?: number | ''
  ip?: string
  keyword?: string
}

/* ---------- 代理规则 ---------- */

export type ConflictType = 'duplicate' | 'prefix' | 'reserved' | 'invalid'

export interface Conflict {
  type: ConflictType
  access_path: string
  rule_id: number | null
  message: string
}

export interface ProxyRuleInput {
  application_id: number
  name: string // 写进生成配置的注释行，单行 1–50 个字符
  access_path: string
  target_scheme: TargetScheme
  target_host: string
  target_port: number
  target_path?: string | null
  path_mode?: PathMode // keep | strip
  enable_websocket?: boolean
  host_header_mode?: HostHeaderMode // platform | upstream
  rewrite_cookie_path?: boolean
  connect_timeout?: number
  read_timeout?: number
  send_timeout?: number
  extra_headers?: ExtraHeader[]
  is_active?: boolean
  remark?: string | null
}

export interface ProxyRule {
  id: number
  name: string
  application_id: number
  app_code: string
  app_name: string
  access_path: string
  is_primary: boolean
  target_scheme: TargetScheme
  target_host: string
  target_port: number
  target_path: string | null
  path_mode: PathMode
  enable_websocket: boolean
  host_header_mode: HostHeaderMode
  rewrite_cookie_path: boolean
  connect_timeout: number
  read_timeout: number
  send_timeout: number
  extra_headers: ExtraHeader[]
  is_active: boolean
  config_status: ConfigStatus
  remark: string | null
  created_at: string
  updated_at: string
}

/** 新增 / 更新规则的返回：规则 + 预检结果 */
export interface ProxyRuleSaveResult extends ProxyRule {
  precheck?: Precheck
}

export interface ProxyRuleListQuery {
  application_id?: number | ''
  is_active?: boolean | ''
  config_status?: ConfigStatus | ''
  keyword?: string // 规则名称 / 访问路径 / 目标地址
}

export interface ConflictCheckInput {
  access_path: string
  target_host?: string
  exclude_id?: number | null // 排除自己（编辑时）
}

export interface ConflictCheckResult {
  ok: boolean
  conflicts: Conflict[]
  target_allowed: boolean
  target_message: string
}

export interface PrecheckInput {
  target_scheme: TargetScheme
  target_host: string
  target_port: number
  target_path?: string | null
}

/* ---------- Nginx 配置 ---------- */

export interface NginxAgentInfo {
  nginx_bin: string
  nginx_etc: string
  fragment_path: string
  pid_file: string
  error_log: string
  upstream_allowlist: string[]
  upstream_domain_allowlist: string[]
}

export interface NginxStatus {
  reachable: boolean // Agent 是否可达；不可达时其余状态显示"未知"，不沿用旧值
  running: boolean
  version: string | null
  master_pid: number | null
  workers: number | null
  started_at: TimeString
  last_reload_at: TimeString
  current_version: number | null // 当前生效的配置版本
  current_version_id: number | null
  published_at: TimeString
  published_by: string | null
  pending_changes: number // 待发布的规则变更数
  drifted: boolean // 线上文件与当前版本不一致
  live_hash: string | null
  current_hash: string | null
  fragment_size: number | null
  fragment_modified_at: TimeString
  agent: NginxAgentInfo | null
}

export type ChangeType = 'added' | 'modified' | 'removed'

export interface ChangeField {
  name: string
  old: string | number | boolean | null
  new: string | number | boolean | null
}

export interface Change {
  type: ChangeType
  access_path: string
  app_code: string
  rule_id: number | null
  name: string
  fields: ChangeField[] | null // 修改时逐字段列出，新增 / 移除时为 null
}

export interface PrecheckItem {
  access_path: string
  app_code: string
  reachable: boolean
  status_code: number | null
  latency_ms: number | null
  error: string | null
}

/** 按当前规则生成的预览（不调用 Agent） */
export interface Preview {
  content: string
  content_hash: string
  rules_hash: string // 规则指纹，贯穿校验与发布
  rule_count: number
  version_no: number // 这次发布将得到的序号
  changes: Change[]
  conflicts: Conflict[] // 必须为空才能发布
  precheck: PrecheckItem[]
}

export interface ValidateInput {
  rules_hash: string
}

export interface ValidateResult {
  valid: boolean
  output: string
}

export interface PublishInput {
  rules_hash: string
  confirmed: true // 页面确认框勾选后才允许为 true
}

export interface RollbackInput {
  version_id: number
  confirmed: true
}

export type PublishStatus = 'success' | 'failed' | 'rolled_back'
export type TriggerType = 'manual' | 'rollback'

export interface Step {
  step: string
  ok: boolean
  ms?: number
  file?: string
}

export interface PublishResult {
  version_id: number
  version_no: number
  content_hash: string
  status: PublishStatus
  duration_ms: number
  rolled_back: boolean // 是否触发过自动回滚
  steps: Step[]
  rollback_to_id: number | null
}

export interface HistoryItem {
  id: number
  version_no: number
  content_hash: string
  rules_hash: string
  rule_count: number
  status: PublishStatus
  is_current: boolean
  trigger_type: TriggerType
  created_by: number | null
  created_by_name: string
  published_at: TimeString
  duration_ms: number | null
  rolled_back: boolean
  error_message: string | null
  validation_output: string | null
  steps: Step[]
  rollback_to_id: number | null
  /** 配置片段字节数（后端用 LENGTH(content) 计算） */
  content_size: number
  created_at: string
}

/** 版本详情：含完整内容 */
export interface HistoryDetail extends HistoryItem {
  content: string
}

export interface HistoryListQuery {
  status?: PublishStatus | ''
  trigger_type?: TriggerType | ''
  start_time?: string
  end_time?: string
  created_by?: number | ''
}

export interface HistoryDiff {
  from: {id: number; version_no: number}
  to: {id: number; version_no: number}
  changes: Change[]
}

/** 线上生效的片段内容，以及与当前版本是否一致（漂移标记） */
export interface CurrentConfig {
  history: HistoryItem | null
  content: string
  content_hash: string
  live_hash: string | null
  live_content: string | null
  drifted: boolean
  reachable: boolean
}

export interface ReloadResult {
  reloaded: boolean
  steps: Step[]
}

export interface ErrorLog {
  lines: string[]
  truncated: boolean
}

/* ---------- 监控与日志 ---------- */

export interface HealthSummary {
  total: number
  healthy: number
  unhealthy: number
  unknown: number
  checking: number
}

/** 健康检查页的一行：某个启用中的应用 */
export interface AppHealth {
  application_id: number
  app_code: string
  name: string
  icon: string
  status: HealthStatus
  last_check_at: TimeString
  last_http_status: number | null
  last_latency_ms: number | null
  last_error: string | null
  failed_count: number
  url: string | null
  stale: boolean // 结果已过期（通常是 worker 未运行）
  /** 最近 12 次检查（旧→新） */
  recent: HealthRecord[]
}

export interface AppsHealth {
  generated_at: string
  stale: boolean
  summary: HealthSummary
  apps: AppHealth[] // 异常在前
}

export interface HealthRecord {
  id: number
  application_id: number
  status: HealthStatus
  http_status: number | null
  latency_ms: number | null
  error: string | null
  checked_at: string
}

export interface HealthRecordQuery {
  status?: HealthStatus | ''
  start_time?: string
  end_time?: string
}

export type AccessResult = 'allow' | 'unauthorized' | 'forbidden' | 'error'

export interface AccessLog {
  id: number
  request_time: string
  session_id: string | null
  code_id: number | null
  application_id: number | null
  app_code: string | null
  method: string
  path: string
  status_code: number
  request_ms: number
  ip: string
  user_agent: string
  result: AccessResult
}

/** 时间范围必填其一：start_time + end_time，或 recent_hours（1–720） */
export interface AccessLogQuery {
  start_time?: string
  end_time?: string
  recent_hours?: number | ''
  application_id?: number | ''
  session_id?: string
  ip?: string
  status_code?: number | ''
  method?: string
  path?: string // 路径前缀
  result?: AccessResult | ''
}

export type OperationResult = 'success' | 'failed'

export interface OperationLog {
  id: number
  created_at: string
  admin_id: number | null // 定时任务触发的操作为 null（操作人是"系统"）
  username: string
  module: string
  action: string
  target_type: string
  target_id: string
  description: string
  method: string
  path: string
  result: OperationResult
  status_code: number | null
  error_message: string | null
  ip: string
  duration_ms: number | null
  trace_id: string
}

/** 操作详情：含脱敏后的请求参数 */
export interface OperationLogDetail extends OperationLog {
  params: Record<string, unknown> | null
}

export interface OperationLogQuery {
  start_time?: string
  end_time?: string
  admin_id?: number | ''
  module?: string
  action?: string
  result?: OperationResult | ''
  keyword?: string
}

/* ---------- 系统与工作台 ---------- */

export interface AdminRoleRef {
  id: number
  code: string
  name: string
}

export interface Admin {
  id: number
  username: string
  display_name: string
  email: string | null
  phone: string | null
  is_active: boolean
  is_superuser: boolean // 超级管理员不可删除
  last_login_at: TimeString
  last_login_ip: string | null
  roles: AdminRoleRef[]
  is_self: boolean // 不能禁用或删除自己
  created_at: string
  updated_at: string
}

export interface AdminCreateInput {
  username: string // 创建后不可修改
  password: string // 至少 10 位且包含字母与数字
  display_name: string
  role_ids: number[]
  email?: string | null
  phone?: string | null
}

export interface AdminUpdateInput {
  display_name: string
  role_ids: number[]
  email?: string | null
  phone?: string | null
}

export interface AdminListQuery {
  keyword?: string // 用户名 / 显示名
  is_active?: boolean | ''
}

export interface ResetPasswordInput {
  new_password: string
}

export type PermissionAction =
  | 'list'
  | 'view'
  | 'create'
  | 'update'
  | 'delete'
  | 'enable'
  | 'reissue'
  | 'extend'
  | 'assign'
  | 'revoke-session'
  | 'export'
  | 'validate'
  | 'publish'
  | 'rollback'
  | 'reload'
  | 'check'
  | 'reset-password'

export interface PermissionActionItem {
  code: string // 权限点，如 app:application:create
  action: PermissionAction | string
  label: string
}

export interface PermissionResource {
  resource: string
  label: string
  actions: PermissionActionItem[]
}

export interface PermissionModule {
  module: string
  label: string
  resources: PermissionResource[]
}

export interface PermissionCatalog {
  modules: PermissionModule[]
}

export interface Role {
  id: number
  code: string
  name: string
  description: string | null
  permissions: string[]
  is_builtin: boolean
  sort: number
  admin_count: number // 仍有管理员使用的角色不可删除
  created_at: string
  updated_at: string
}

export interface RoleInput {
  code: string
  name: string
  description?: string | null
  permissions: string[]
  sort?: number
}

export type ConfigValueType = 'string' | 'int' | 'bool' | 'json'
export type ConfigValue = string | number | boolean | unknown[] | {[key: string]: unknown} | null

export interface ConfigItem {
  config_key: string
  config_value: ConfigValue // 按类型解析后输出
  value_type: ConfigValueType
  group: string
  label: string
  description: string
  is_builtin: boolean // 内置参数不可删除
  is_readonly: boolean
  sort: number
  default: ConfigValue
}

export interface ConfigGroup {
  group: string
  label: string
  items: ConfigItem[]
}

export interface ConfigSaveInput {
  items: {config_key: string; config_value: string}[]
}

export interface DashboardNginx {
  reachable: boolean
  running: boolean
  pending_changes: number
  drifted: boolean
  current_version: number | null
}

export type AlertLevel = 'error' | 'warning' | 'info'

export interface DashboardAlert {
  level: AlertLevel
  code: string
  message: string
  app_code: string | null
}

export interface Dashboard {
  apps: {total: number; active: number; unhealthy: number; unknown: number}
  auth_codes: {total: number; active: number; disabled: number; expiring_7d: number}
  nginx: DashboardNginx
  recent_publishes: HistoryItem[] // 最近 5 条
  unhealthy_apps: AppHealth[]
  alerts: DashboardAlert[]
}
