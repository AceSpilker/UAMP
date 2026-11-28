// 代理规则管理的全部逻辑：列表筛选、行级冲突检测、启停、删除、新增/编辑表单（含实时冲突检测与连通性预检）。
// 由 index.vue 持有，窗口跨过断点、两份视图互换时不丢。不引用任何组件库。
import {computed, nextTick, onMounted, onScopeDispose, reactive, ref, watch} from 'vue'
import type {ComputedRef, Ref, WritableComputedRef} from 'vue'
import {useRoute} from 'vue-router'
import {appApi} from '@/api/admin/app'
import {proxyRuleApi} from '@/api/admin/proxyRule'
import {useListPage} from '@/composables/useListPage'
import {usePermission} from '@/composables/usePermission'
import type {ViewState} from '@/composables/useViewProps'
import {errorText, fieldErrors} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {confirm, revealFirstError, toast} from '@/ui/feedback'
import {dictLabel} from '@/utils/dict'
import type {
  Application,
  Conflict,
  ConfigStatus,
  HostHeaderMode,
  Precheck,
  ProxyRule,
  ProxyRuleInput,
  TargetScheme,
} from '@/types'

/** 访问路径：以 / 开头的单段小写字母、数字与连字符（与后端一致） */
const PATH_RE = /^\/[a-z0-9][a-z0-9-]{0,62}$/
/** 目标路径：以 / 开头并以 / 结尾，段内只有字母、数字、-、_ */
const TARGET_PATH_RE = /^\/(?:[A-Za-z0-9_-]+\/)*$/
/** 名称里不允许出现 #、花括号与尖括号（会写进生成配置的注释行）；控制字符单独按码点判断 */
const NAME_BAD_RE = /[#{}<>]/

/** 是否包含控制字符（换行、回车之外的控制字符都不允许写进注释行） */
function hasControlChar(text: string): boolean {
  return Array.from(text).some((ch) => {
    const code = ch.codePointAt(0) ?? 0
    return code < 32 || code === 127
  })
}
/** 合法的 HTTP 头名称（RFC 7230 token） */
const HEADER_NAME_RE = /^[!#$%&'*+.^_`|~0-9A-Za-z-]+$/
/** 请求头值：单行可打印 ASCII */
const HEADER_VALUE_RE = /^[\x20-\x7E]*$/
/** 请求头值里明确禁止的字符 */
const HEADER_VALUE_BAD_RE = /[";#\\{}]/
/** 平台需要自己控制的请求头，不允许通过附加请求头覆盖 */
const RESERVED_HEADERS = [
  'host',
  'cookie',
  'connection',
  'upgrade',
  'content-length',
  'transfer-encoding',
  'authorization',
  'expect',
  'te',
  'trailer',
  'proxy-connection',
  'proxy-authenticate',
  'keep-alive',
]

export interface RuleQuery {
  keyword: string
  application_id: number | ''
  is_active: boolean | ''
  config_status: ConfigStatus | ''
}

export interface RuleForm {
  application_id: number | null
  name: string
  access_path: string
  target_scheme: TargetScheme
  target_host: string
  target_port: number | null
  target_path: string
  path_mode: 'keep' | 'strip'
  enable_websocket: boolean
  host_header_mode: HostHeaderMode
  rewrite_cookie_path: boolean
  connect_timeout: number
  read_timeout: number
  send_timeout: number
  extra_headers: {name: string; value: string}[]
  is_active: boolean
  remark: string
}

/** 访问路径的实时检测结果 */
export interface PathCheck {
  state: 'idle' | 'checking' | 'ok' | 'bad' | 'conflict'
  message: string
  conflicts: Conflict[]
  /** checkConflicts 一并返回目标是否在允许网段内 */
  targetAllowed: boolean | null
  targetMessage: string
}

export interface Option<V> {
  label: string
  value: V
}

export interface RulePageState {
  // 列表（useListPage）
  query: RuleQuery
  rows: Ref<ProxyRule[]>
  total: Ref<number>
  loading: Ref<boolean>
  error: Ref<string | null>
  page: WritableComputedRef<number>
  pageSize: WritableComputedRef<number>
  finished: Ref<boolean>
  refreshing: Ref<boolean>
  load: () => Promise<void>
  search: () => Promise<void>
  reset: () => Promise<void>
  loadMore: () => Promise<void>
  refresh: () => Promise<void>
  // 下拉选项（筛选项与应用选择）
  apps: Ref<Application[]>
  appOptions: ComputedRef<Option<number>[]>
  appFilterOptions: ComputedRef<Option<number | ''>[]>
  activeOptions: ComputedRef<Option<boolean | ''>[]>
  activeFilterOptions: ComputedRef<Option<'' | '1' | '0'>[]>
  activeFilter: Ref<'' | '1' | '0'>
  statusOptions: ComputedRef<Option<ConfigStatus>[]>
  statusFilterOptions: ComputedRef<Option<ConfigStatus | ''>[]>
  // 权限
  canCreate: ComputedRef<boolean>
  canUpdate: ComputedRef<boolean>
  canDelete: ComputedRef<boolean>
  canEnable: ComputedRef<boolean>
  // 行级冲突检测
  rowConflicts: Ref<Record<number, Conflict[]>>
  checkingRows: Ref<boolean>
  switchBusyId: Ref<number | null>
  checkRows: () => Promise<void>
  hasConflict: (row: ProxyRule) => boolean
  toggleActive: (row: ProxyRule) => Promise<void>
  askRemove: (row: ProxyRule) => Promise<void>
  // 冲突详情（PC 的 popover 与手机的弹层共用）
  conflictOpen: Ref<boolean>
  conflictLoading: Ref<boolean>
  conflictPath: Ref<string>
  conflicts: Ref<Conflict[]>
  conflictBlocked: Ref<boolean>
  conflictBlockedMessage: Ref<string>
  openConflictDetail: (row: ProxyRule) => Promise<void>
  // 手机端"更多"操作
  sheetOpen: Ref<boolean>
  sheetActions: ComputedRef<{key: string; name: string; color?: string}[]>
  openSheet: (row: ProxyRule) => void
  pickSheet: (key: string) => Promise<void>
  // 表单
  formOpen: Ref<boolean>
  saving: Ref<boolean>
  editing: Ref<ProxyRule | null>
  form: RuleForm
  errors: Record<string, string>
  pathCheck: PathCheck
  prechecking: Ref<boolean>
  precheck: Ref<Precheck | null>
  precheckText: Ref<string>
  dirty: ComputedRef<boolean>
  formTitle: ComputedRef<string>
  schemeOptions: Option<TargetScheme>[]
  hostModeOptions: ComputedRef<Option<HostHeaderMode>[]>
  openCreate: () => void
  openEdit: (row: ProxyRule) => void
  resetForm: () => void
  addHeader: () => void
  removeHeader: (index: number) => void
  runPrecheck: () => Promise<void>
  submit: () => Promise<void>
  // 展示辅助
  targetText: (row: ProxyRule) => string
}

function emptyForm(): RuleForm {
  return {
    application_id: null,
    name: '',
    access_path: '',
    target_scheme: 'http',
    target_host: '',
    target_port: null,
    target_path: '/',
    path_mode: 'strip',
    enable_websocket: false,
    host_header_mode: 'platform',
    rewrite_cookie_path: true,
    connect_timeout: 5,
    read_timeout: 60,
    send_timeout: 60,
    extra_headers: [],
    is_active: true,
    remark: '',
  }
}

/** 视图组件收到的状态：useViewProps 解包后的形状（页面私有子组件的 props 用它） */
export type RulePageView = ViewState<RulePageState>

export function useRulePage(): RulePageState {
  const t = i18n.global.t
  const route = useRoute()
  const {can} = usePermission()

  const list = useListPage<ProxyRule, RuleQuery>({
    fetcher: (query) => proxyRuleApi.list(query),
    defaults: {keyword: '', application_id: '', is_active: '', config_status: ''},
    sync: true,
  })
  const {query, rows, load, search} = list

  // 手机端的启用状态筛选（下拉项取值只能是字符串），与 query.is_active 同步
  const activeFilter = ref<'' | '1' | '0'>(
    query.is_active === '' ? '' : query.is_active ? '1' : '0',
  )
  watch(activeFilter, (v) => {
    query.is_active = v === '' ? '' : v === '1'
    void search()
  })

  // 应用列表：筛选下拉与表单下拉共用（一次取 100 个，规则页够用）
  const apps = ref<Application[]>([])
  const appsLoading = ref(false)
  async function loadApps() {
    if (appsLoading.value) return
    appsLoading.value = true
    try {
      const data = await appApi.listApps({page: 1, page_size: 100})
      apps.value = data.list
    } catch {
      // 筛选下拉取不到应用时保留"全部"，表单选择器为空
    } finally {
      appsLoading.value = false
    }
  }

  const canCreate = computed(() => can('proxy:rule:create'))
  const canUpdate = computed(() => can('proxy:rule:update'))
  const canDelete = computed(() => can('proxy:rule:delete'))
  const canEnable = computed(() => can('proxy:rule:enable'))

  /* ---------- 行级冲突检测（工具栏按钮）：限制并发 4 ---------- */
  const rowConflicts = ref<Record<number, Conflict[]>>({})
  const checkingRows = ref(false)

  async function checkRows() {
    if (checkingRows.value || rows.value.length === 0) return
    checkingRows.value = true
    const targets = rows.value
    const results: Record<number, Conflict[]> = {}
    let index = 0
    const worker = async () => {
      while (index < targets.length) {
        const row = targets[index++]
        try {
          const res = await proxyRuleApi.checkConflicts({
            access_path: row.access_path,
            target_host: row.target_host,
            exclude_id: row.id,
          })
          results[row.id] = res.conflicts
        } catch {
          results[row.id] = []
        }
      }
    }
    await Promise.all(Array.from({length: Math.min(4, targets.length)}, () => worker()))
    rowConflicts.value = results
    checkingRows.value = false
    const bad = Object.values(results).filter((l) => l.length > 0).length
    void toast(
      bad > 0 ? t('proxy.rule.checkDone', {n: bad}) : t('proxy.rule.checkClean'),
      bad > 0 ? 'error' : 'success',
    )
  }

  function hasConflict(row: ProxyRule): boolean {
    return Boolean(rowConflicts.value[row.id]?.length) || row.config_status === 'conflict'
  }

  /* ---------- 启用 / 停用：开关即时生效 ---------- */
  const switchBusyId = ref<number | null>(null)

  async function toggleActive(row: ProxyRule) {
    if (!canEnable.value || switchBusyId.value !== null) return
    switchBusyId.value = row.id
    try {
      const updated = row.is_active
        ? await proxyRuleApi.disable(row.id)
        : await proxyRuleApi.enable(row.id)
      const idx = rows.value.findIndex((r) => r.id === row.id)
      if (idx >= 0) rows.value[idx] = updated
      // 启用时后端重新做了一次冲突检测：把最新的冲突对象拉回来标在行上
      try {
        const res = await proxyRuleApi.checkConflicts({
          access_path: updated.access_path,
          target_host: updated.target_host,
          exclude_id: updated.id,
        })
        rowConflicts.value[updated.id] = res.conflicts
      } catch {
        rowConflicts.value[updated.id] = []
      }
      void toast(
        row.is_active
          ? t('proxy.rule.disabled', {name: row.name})
          : t('proxy.rule.enabled', {name: row.name}),
      )
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      switchBusyId.value = null
    }
  }

  async function askRemove(row: ProxyRule) {
    const ok = await confirm({
      title: t('common.confirmDeleteTitle'),
      message: t('proxy.rule.deleteConfirm', {name: row.name}),
      confirmText: t('common.delete'),
      danger: true,
    })
    if (!ok) return
    try {
      await proxyRuleApi.remove(row.id)
      void toast(t('proxy.rule.deleted'))
      await load()
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  /* ---------- 冲突详情：点状态标签弹出 ---------- */
  const conflictOpen = ref(false)
  const conflictLoading = ref(false)
  const conflictPath = ref('')
  const conflicts = ref<Conflict[]>([])
  const conflictBlocked = ref(false)
  const conflictBlockedMessage = ref('')

  async function openConflictDetail(row: ProxyRule) {
    conflictPath.value = row.access_path
    conflicts.value = []
    conflictBlocked.value = false
    conflictBlockedMessage.value = ''
    conflictOpen.value = true
    conflictLoading.value = true
    try {
      const res = await proxyRuleApi.checkConflicts({
        access_path: row.access_path,
        target_host: row.target_host,
        exclude_id: row.id,
      })
      conflicts.value = res.conflicts
      conflictBlocked.value = !res.target_allowed
      conflictBlockedMessage.value = res.target_message
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      conflictLoading.value = false
    }
  }

  /* ---------- 手机端"更多"操作面板 ---------- */
  const sheetRow = ref<ProxyRule | null>(null)
  const sheetOpen = ref(false)

  function openSheet(row: ProxyRule) {
    sheetRow.value = row
    sheetOpen.value = true
  }

  const sheetActions = computed<{key: string; name: string; color?: string}[]>(() => {
    const row = sheetRow.value
    if (!row) return []
    const acts: {key: string; name: string; color?: string}[] = []
    if (canEnable.value)
      acts.push({key: 'toggle', name: row.is_active ? t('common.disable') : t('common.enable')})
    acts.push({key: 'conflict', name: t('proxy.rule.conflictTitle')})
    if (canDelete.value) acts.push({key: 'delete', name: t('common.delete'), color: '#dc2626'})
    return acts
  })

  async function pickSheet(key: string) {
    const row = sheetRow.value
    sheetOpen.value = false
    if (!row) return
    if (key === 'toggle') await toggleActive(row)
    else if (key === 'conflict') await openConflictDetail(row)
    else if (key === 'delete') await askRemove(row)
  }

  /* ---------- 表单 ---------- */
  const formOpen = ref(false)
  const saving = ref(false)
  const editing = ref<ProxyRule | null>(null)
  const form = reactive(emptyForm())
  const errors = reactive<Record<string, string>>({})
  const pathCheck = reactive<PathCheck>({
    state: 'idle',
    message: '',
    conflicts: [],
    targetAllowed: null,
    targetMessage: '',
  })
  const prechecking = ref(false)
  const precheck = ref<Precheck | null>(null)
  const precheckText = ref('')
  const baseline = ref('')

  function resetForm() {
    Object.assign(form, emptyForm())
    for (const k of Object.keys(errors)) delete errors[k]
    pathCheck.state = 'idle'
    pathCheck.message = ''
    pathCheck.conflicts = []
    pathCheck.targetAllowed = null
    pathCheck.targetMessage = ''
    precheck.value = null
    precheckText.value = ''
    baseline.value = JSON.stringify(form)
  }

  function openCreate() {
    editing.value = null
    resetForm()
    formOpen.value = true
  }

  function openEdit(row: ProxyRule) {
    editing.value = row
    resetForm()
    Object.assign(form, {
      application_id: row.application_id,
      name: row.name,
      access_path: row.access_path,
      target_scheme: row.target_scheme,
      target_host: row.target_host,
      target_port: row.target_port,
      target_path: row.target_path ?? '/',
      path_mode: row.path_mode,
      enable_websocket: row.enable_websocket,
      host_header_mode: row.host_header_mode,
      rewrite_cookie_path: row.rewrite_cookie_path,
      connect_timeout: row.connect_timeout,
      read_timeout: row.read_timeout,
      send_timeout: row.send_timeout,
      extra_headers: row.extra_headers.map((h) => ({name: h.name, value: h.value})),
      is_active: row.is_active,
      remark: row.remark ?? '',
    })
    baseline.value = JSON.stringify(form)
    formOpen.value = true
  }

  const dirty = computed(() => JSON.stringify(form) !== baseline.value)
  const formTitle = computed(() =>
    editing.value ? t('proxy.rule.form.editTitle') : t('proxy.rule.form.createTitle'),
  )

  /* 实时冲突检测：访问路径或目标地址变化后 500ms 触发一次 */
  let checkTimer: number | undefined
  watch(
    () => `${form.access_path}\n${form.target_host}`,
    () => {
      if (!formOpen.value) return
      if (checkTimer !== undefined) window.clearTimeout(checkTimer)
      checkTimer = window.setTimeout(() => {
        checkTimer = undefined
        void runPathCheck()
      }, 500)
    },
  )
  onScopeDispose(() => {
    if (checkTimer !== undefined) window.clearTimeout(checkTimer)
  })

  async function runPathCheck() {
    if (!formOpen.value) return
    const path = form.access_path.trim()
    if (!path) {
      pathCheck.state = 'idle'
      pathCheck.message = ''
      pathCheck.conflicts = []
      pathCheck.targetAllowed = null
      pathCheck.targetMessage = ''
      return
    }
    if (!PATH_RE.test(path)) {
      pathCheck.state = 'bad'
      pathCheck.message = t('proxy.rule.form.pathBad')
      pathCheck.conflicts = []
      return
    }
    pathCheck.state = 'checking'
    pathCheck.message = t('proxy.rule.form.pathChecking')
    try {
      const res = await proxyRuleApi.checkConflicts({
        access_path: path,
        target_host: form.target_host.trim() || undefined,
        exclude_id: editing.value?.id,
      })
      pathCheck.conflicts = res.conflicts
      pathCheck.targetAllowed = res.target_allowed
      pathCheck.targetMessage = res.target_message
      if (res.conflicts.length > 0) {
        pathCheck.state = 'conflict'
        pathCheck.message = t('proxy.rule.form.pathConflict', {n: res.conflicts.length})
      } else {
        pathCheck.state = 'ok'
        pathCheck.message = t('proxy.rule.form.pathOk')
      }
    } catch (err) {
      pathCheck.state = 'bad'
      pathCheck.message = errorText(err)
      pathCheck.conflicts = []
    }
  }

  function addHeader() {
    if (form.extra_headers.length >= 20) return
    form.extra_headers.push({name: '', value: ''})
  }

  function removeHeader(index: number) {
    form.extra_headers.splice(index, 1)
  }

  /* 连通性预检：结果仅提示，不阻止保存 */
  async function runPrecheck() {
    const host = form.target_host.trim()
    const port = Number(form.target_port)
    if (!host || !Number.isInteger(port)) {
      errors.target_host ||= t('proxy.rule.form.err.host')
      return
    }
    prechecking.value = true
    precheck.value = null
    try {
      const res = await proxyRuleApi.precheck({
        target_scheme: form.target_scheme,
        target_host: host,
        target_port: port,
        target_path: form.path_mode === 'strip' ? form.target_path.trim() || '/' : null,
      })
      precheck.value = res
      precheckText.value = res.reachable
        ? t('proxy.rule.form.precheckOk', {
            code: String(res.status_code ?? '—'),
            ms: String(res.latency_ms ?? '—'),
          })
        : t('proxy.rule.form.precheckBad', {error: res.error ?? ''})
    } catch (err) {
      precheck.value = null
      precheckText.value = errorText(err)
    } finally {
      prechecking.value = false
    }
  }

  function validateForm(): boolean {
    for (const k of Object.keys(errors)) delete errors[k]
    if (!form.application_id) errors.application_id = t('proxy.rule.form.err.app')
    const name = form.name.trim()
    if (!name) errors.name = t('proxy.rule.form.err.name')
    else if (name.length > 50) errors.name = t('proxy.rule.form.err.nameLong')
    else if (NAME_BAD_RE.test(name) || hasControlChar(name))
      errors.name = t('proxy.rule.form.err.nameChars')
    const path = form.access_path.trim()
    if (!path) errors.access_path = t('proxy.rule.form.err.path')
    else if (!PATH_RE.test(path)) errors.access_path = t('proxy.rule.form.err.pathFormat')
    else if (pathCheck.state === 'conflict')
      errors.access_path = t('proxy.rule.form.err.pathConflict')
    if (!form.target_host.trim()) errors.target_host = t('proxy.rule.form.err.host')
    const port = Number(form.target_port)
    if (!Number.isInteger(port) || port < 1 || port > 65535)
      errors.target_port = t('proxy.rule.form.err.port')
    if (form.path_mode === 'strip' && !TARGET_PATH_RE.test(form.target_path.trim()))
      errors.target_path = t('proxy.rule.form.err.targetPath')
    for (const key of ['connect_timeout', 'read_timeout', 'send_timeout'] as const) {
      const v = Number(form[key])
      if (!Number.isInteger(v) || v < 1 || v > 3600) errors[key] = t('proxy.rule.form.err.timeout')
    }
    if (form.extra_headers.length > 20) errors.extra_headers = t('proxy.rule.form.err.headerMany')
    form.extra_headers.forEach((h, i) => {
      const nm = h.name.trim()
      if (!HEADER_NAME_RE.test(nm))
        errors[`extra_headers.${i}.name`] = t('proxy.rule.form.err.headerName')
      else if (RESERVED_HEADERS.includes(nm.toLowerCase()))
        errors[`extra_headers.${i}.name`] = t('proxy.rule.form.err.headerReserved', {name: nm})
      if (!HEADER_VALUE_RE.test(h.value) || HEADER_VALUE_BAD_RE.test(h.value))
        errors[`extra_headers.${i}.value`] = t('proxy.rule.form.err.headerValue')
    })
    return Object.keys(errors).length === 0
  }

  // 点过保存后输入实时跟随：改对了红字立即消失，改错了换成新的提示
  watch(form, () => {
    if (formOpen.value && !saving.value && Object.keys(errors).length > 0) validateForm()
  })

  async function submit() {
    if (saving.value) return
    if (pathCheck.state === 'checking') await runPathCheck()
    if (!validateForm()) {
      nextTick(revealFirstError) // 滚动并聚焦到第一个出错字段
      return
    }
    if (pathCheck.state === 'conflict') {
      errors.access_path = t('proxy.rule.form.err.pathConflict')
      nextTick(revealFirstError)
      return
    }
    saving.value = true
    const payload: ProxyRuleInput = {
      application_id: Number(form.application_id),
      name: form.name.trim(),
      access_path: form.access_path.trim(),
      target_scheme: form.target_scheme,
      target_host: form.target_host.trim(),
      target_port: Number(form.target_port),
      target_path: form.path_mode === 'strip' ? form.target_path.trim() || '/' : null,
      path_mode: form.path_mode,
      enable_websocket: form.enable_websocket,
      host_header_mode: form.host_header_mode,
      rewrite_cookie_path: form.rewrite_cookie_path,
      connect_timeout: Number(form.connect_timeout),
      read_timeout: Number(form.read_timeout),
      send_timeout: Number(form.send_timeout),
      extra_headers: form.extra_headers.map((h) => ({name: h.name.trim(), value: h.value})),
      is_active: form.is_active,
      remark: form.remark.trim() || null,
    }
    try {
      const saved = editing.value
        ? await proxyRuleApi.update(editing.value.id, payload)
        : await proxyRuleApi.create(payload)
      // 保存返回的预检结果只作提示
      const pc = saved.precheck
      if (pc) {
        void toast(
          pc.reachable
            ? t('proxy.rule.form.precheckInfo', {
                code: String(pc.status_code ?? '—'),
                ms: String(pc.latency_ms ?? '—'),
              })
            : t('proxy.rule.form.precheckInfoBad', {error: pc.error ?? ''}),
          'info',
        )
      } else {
        void toast(t('proxy.rule.form.saved'))
      }
      formOpen.value = false
      await load()
    } catch (err) {
      const fields = fieldErrors(err)
      for (const [k, v] of Object.entries(fields)) {
        // 后端的字段路径可能带前缀（如 rule.access_path）：去掉前缀落到表单字段上
        const short = k.startsWith('extra_headers')
          ? k
          : k.includes('.')
            ? k.slice(k.lastIndexOf('.') + 1)
            : k
        errors[short] = v
      }
      if (Object.keys(fields).length === 0) void toast(errorText(err), 'error')
    } finally {
      saving.value = false
    }
  }

  /* ---------- 下拉选项 ---------- */
  const appOptions = computed(() => apps.value.map((a) => ({label: a.name, value: a.id})))
  const appFilterOptions = computed(() => [
    {label: t('proxy.rule.filterApp'), value: '' as const},
    ...apps.value.map((a) => ({label: a.name, value: a.id})),
  ])
  const activeOptions = computed<Option<boolean | ''>[]>(() => [
    {label: t('proxy.rule.filterActive'), value: ''},
    {label: t('common.status.active.enabled'), value: true},
    {label: t('common.status.active.disabled'), value: false},
  ])
  const activeFilterOptions = computed<Option<'' | '1' | '0'>[]>(() => [
    {label: t('proxy.rule.filterActive'), value: ''},
    {label: t('common.status.active.enabled'), value: '1'},
    {label: t('common.status.active.disabled'), value: '0'},
  ])
  const statusOptions = computed(() =>
    (['published', 'pending', 'conflict', 'disabled'] as ConfigStatus[]).map((v) => ({
      label: dictLabel('config', v),
      value: v,
    })),
  )
  const statusFilterOptions = computed(() => [
    {label: t('proxy.rule.filterStatus'), value: '' as const},
    ...statusOptions.value,
  ])
  const schemeOptions: Option<TargetScheme>[] = [
    {label: 'http', value: 'http'},
    {label: 'https', value: 'https'},
  ]
  const hostModeOptions = computed<Option<HostHeaderMode>[]>(() =>
    (['platform', 'upstream'] as HostHeaderMode[]).map((v) => ({
      label: dictLabel('hostHeaderMode', v),
      value: v,
    })),
  )

  function targetText(row: ProxyRule): string {
    return `${row.target_scheme}://${row.target_host}:${row.target_port}`
  }

  /* 重置：同时清掉手机端的启用状态筛选 */
  async function resetAll() {
    activeFilter.value = ''
    await list.reset()
  }

  onMounted(() => {
    void loadApps()
    // 工作台快捷入口 ?create=1：直接打开新增表单
    if (route.query.create === '1' && canCreate.value) openCreate()
  })

  return {
    query,
    rows,
    total: list.total,
    loading: list.loading,
    error: list.error,
    page: list.page,
    pageSize: list.pageSize,
    finished: list.finished,
    refreshing: list.refreshing,
    load: list.load,
    search: list.search,
    reset: resetAll,
    loadMore: list.loadMore,
    refresh: list.refresh,
    apps,
    appOptions,
    appFilterOptions,
    activeOptions,
    activeFilterOptions,
    activeFilter,
    statusOptions,
    statusFilterOptions,
    canCreate,
    canUpdate,
    canDelete,
    canEnable,
    rowConflicts,
    checkingRows,
    switchBusyId,
    checkRows,
    hasConflict,
    toggleActive,
    askRemove,
    conflictOpen,
    conflictLoading,
    conflictPath,
    conflicts,
    conflictBlocked,
    conflictBlockedMessage,
    openConflictDetail,
    sheetOpen,
    sheetActions,
    openSheet,
    pickSheet,
    formOpen,
    saving,
    editing,
    form,
    errors,
    pathCheck,
    prechecking,
    precheck,
    precheckText,
    dirty,
    formTitle,
    schemeOptions,
    hostModeOptions,
    openCreate,
    openEdit,
    resetForm,
    addHeader,
    removeHeader,
    runPrecheck,
    submit,
    targetText,
  }
}

/** 视图需要的实体类型随用随取（本文件只 re-export，不重复定义） */
export type {ProxyRule} from '@/types'
