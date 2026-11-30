// 应用列表页的全部逻辑：检索与分页、启停、图标探测与上传、立即健康检查、删除确认，
// 以及新增 / 编辑表单（访问路径实时冲突检测、目标连通性预检、字段级错误展示）。
// 状态由 index.vue 持有：窗口跨过断点、两份视图互换时筛选条件与弹层状态不丢。
import {computed, nextTick, onBeforeUnmount, onMounted, reactive, ref, watch} from 'vue'
import type {ComputedRef, Ref, WritableComputedRef} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {appApi} from '@/api/admin/app'
import {proxyRuleApi} from '@/api/admin/proxyRule'
import {useListPage} from '@/composables/useListPage'
import {usePermission} from '@/composables/usePermission'
import {i18n} from '@/i18n'
import {errorText, fieldErrors as toFieldErrors} from '@/i18n/errors'
import {confirm, revealFirstError, toast} from '@/ui/feedback'
import {dictLabel} from '@/utils/dict'
import type {
  AppDetail,
  AppGroup,
  AppInput,
  AppListQuery,
  Application,
  ConflictCheckResult,
  IconSource,
  IconStatus,
  PageQuery,
  PathMode,
  Precheck,
  TargetScheme,
  TimeString,
} from '@/types'

/** 检索条件。值都用字符串：地址栏恢复后类型不变；数字条件在请求前转换 */
export interface AppQuery {
  keyword: string
  group_id: string
  is_active: '' | 'true' | 'false'
}

/** 应用表单的数据（target_port 用字符串承载输入，提交前转数字） */
export interface AppFormModel {
  code: string
  name: string
  group_id: number // 0 = 未分组
  description: string
  show_in_portal: boolean
  icon_auto_refresh: boolean
  health_enabled: boolean
  health_path: string
  access_path: string
  target_scheme: TargetScheme
  target_host: string
  target_port: string
  target_path: string
  path_mode: PathMode
}

/** 编辑态的图标栏：当前图标、来源与最近一次探测的结果 */
export interface IconView {
  appId: number
  icon: string
  source: IconSource
  checkedAt: TimeString
  status: IconStatus | null
  error: string | null
}

/** 应用详情里接口额外带的删除影响字段（契约有、骨架类型未列，这里补充读取） */
type AppDetailImpact = AppDetail & {code_count?: number}

/** 应用编码：大写字母开头，仅大写字母、数字与下划线（与服务端同规则） */
const CODE_RE = /^[A-Z][A-Z0-9_]{1,63}$/
/** 健康检查路径：以 / 开头 */
const HEALTH_PATH_RE = /^\/\S*$/

const FORM_DEFAULTS: AppFormModel = {
  code: '',
  name: '',
  group_id: 0,
  description: '',
  show_in_portal: true,
  icon_auto_refresh: true,
  health_enabled: true,
  health_path: '/',
  access_path: '',
  target_scheme: 'http',
  target_host: '',
  target_port: '',
  target_path: '',
  path_mode: 'strip',
}

/** 字符串检索条件 → 接口的查询参数 */
function toListQuery(q: AppQuery & PageQuery): AppListQuery & PageQuery {
  return {
    keyword: q.keyword,
    group_id: q.group_id === '' ? '' : Number(q.group_id),
    is_active: q.is_active === '' ? '' : q.is_active === 'true',
    page: q.page,
    page_size: q.page_size,
  }
}

export interface AppListPageState {
  query: AppQuery
  rows: Ref<Application[]>
  total: Ref<number>
  loading: Ref<boolean>
  refreshing: Ref<boolean>
  finished: Ref<boolean>
  error: Ref<string | null>
  page: WritableComputedRef<number>
  pageSize: WritableComputedRef<number>
  /** 检索区的分组选项（全部分组） */
  groupOptions: ComputedRef<{label: string; value: string}[]>
  /** 表单里的分组选项（启用中的分组 + 未分组） */
  formGroupOptions: ComputedRef<{label: string; value: number}[]>
  /** 工具栏的启用 / 停用计数（当前已加载的行；接口没有全量聚合，分页时只统计当前页） */
  enabledCount: ComputedRef<number>
  disabledCount: ComputedRef<number>
  canCreate: ComputedRef<boolean>
  canUpdate: ComputedRef<boolean>
  canEnable: ComputedRef<boolean>
  canDelete: ComputedRef<boolean>
  canCheck: ComputedRef<boolean>
  reload: () => Promise<void>
  search: () => Promise<void>
  reset: () => Promise<void>
  loadMore: () => Promise<void>
  refresh: () => Promise<void>
  /** 行内操作 */
  /** 跳到代理规则页并按应用名 / 编码过滤 */
  proxyLink: (row: Application) => void
  toggleActive: (row: Application) => Promise<void>
  checkHealthNow: (row: Application) => Promise<void>
  probeRowIcon: (row: Application) => Promise<void>
  askDelete: (row: Application) => Promise<void>
  /** 新增 / 编辑表单 */
  formOpen: Ref<boolean>
  formTitle: ComputedRef<string>
  saving: Ref<boolean>
  formError: Ref<string | null>
  fieldErrors: Ref<Record<string, string>>
  form: AppFormModel
  editingId: Ref<number | null>
  editingIcon: Ref<IconView | null>
  conflict: Ref<ConflictCheckResult | null>
  conflictChecking: Ref<boolean>
  precheck: Ref<Precheck | null>
  prechecking: Ref<boolean>
  iconProbing: Ref<boolean>
  iconUploading: Ref<boolean>
  openCreate: () => void
  openEdit: (row: Application) => Promise<void>
  resetForm: () => void
  formDirty: ComputedRef<boolean>
  submitForm: () => Promise<void>
  runPrecheck: () => void
  probeFormIcon: () => Promise<void>
  onIconFile: (file: File) => Promise<void>
}

export function useAppList(): AppListPageState {
  const route = useRoute()
  const router = useRouter()
  const {can} = usePermission()
  const t = i18n.global.t

  const list = useListPage<Application, AppQuery>({
    fetcher: async (q) => {
      const data = await appApi.listApps(toListQuery(q))
      return {list: data.list, total: data.total}
    },
    defaults: {keyword: '', group_id: '', is_active: ''},
    sync: true,
  })

  const groups = ref<AppGroup[]>([])
  const canCreate = computed(() => can('app:application:create'))
  const canUpdate = computed(() => can('app:application:update'))
  const canEnable = computed(() => can('app:application:enable'))
  const canDelete = computed(() => can('app:application:delete'))
  const canCheck = computed(() => can('monitor:health:check'))

  async function loadGroups() {
    try {
      groups.value = await appApi.listGroups()
    } catch {
      // 分组加载失败不阻塞列表：检索下拉与表单下拉显示为空
    }
  }

  const groupOptions = computed(() =>
    groups.value.map((g) => ({label: g.name, value: String(g.id)})),
  )
  const formGroupOptions = computed(() => [
    ...groups.value.filter((g) => g.is_active).map((g) => ({label: g.name, value: g.id})),
    {label: t('app.group.ungrouped'), value: 0},
  ])

  /** 工具栏的启用 / 停用计数：按已加载的行统计（接口没有全量聚合，多页时只是当前页的计数） */
  const enabledCount = computed(() => list.rows.value.filter((r) => r.is_active).length)
  const disabledCount = computed(() => list.rows.value.length - enabledCount.value)

  /** 就地替换一行（启停、探测、检查之后列表立即反映结果） */
  function replaceRow(updated: Application) {
    const idx = list.rows.value.findIndex((r) => r.id === updated.id)
    if (idx >= 0) list.rows.value[idx] = updated
  }

  /** 代理配置：跳到代理规则页，按应用名（回退编码）预填关键字 */
  function proxyLink(row: Application) {
    void router.push({path: '/admin/proxy/rule', query: {keyword: row.name || row.code}})
  }

  async function toggleActive(row: Application) {
    if (!canEnable.value) return
    if (row.is_active) {
      const ok = await confirm({
        title: t('app.list.disableTitle'),
        message: t('app.list.disableImpact', {name: row.name}),
        confirmText: t('common.disable'),
        danger: true,
      })
      if (!ok) return
    }
    try {
      const updated = row.is_active
        ? await appApi.enableApp(row.id)
        : await appApi.disableApp(row.id)
      replaceRow(updated)
      void toast(
        t(row.is_active ? 'app.list.enabledToast' : 'app.list.disabledToast', {name: row.name}),
      )
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  async function checkHealthNow(row: Application) {
    try {
      const res = await appApi.checkHealth(row.id)
      replaceRow({
        ...row,
        health: {
          ...row.health,
          status: res.status,
          last_check_at: res.checked_at,
          last_http_status: res.http_status,
          last_latency_ms: res.latency_ms,
          last_error: res.error,
        },
      })
      void toast(t('app.list.checkDone', {status: dictLabel('health', res.status)}))
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  async function probeRowIcon(row: Application) {
    try {
      const res = await appApi.probeIcon(row.id)
      replaceRow({
        ...row,
        icon: res.icon,
        icon_source: res.icon_source,
        icon_checked_at: res.icon_checked_at,
        icon_status: res.status,
        icon_error: res.icon_error,
      })
      const okTone = res.status === 'ok' || res.status === 'unchanged'
      void toast(
        t('app.list.probeDone', {status: dictLabel('iconStatus', res.status)}),
        okTone ? 'success' : 'info',
      )
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  async function askDelete(row: Application) {
    // 先取详情拿到影响范围：关联的授权码数与将被一并停用的规则数
    let detail: AppDetailImpact | null = null
    try {
      detail = await appApi.getApp(row.id)
    } catch {
      // 取不到详情就按未知影响继续，后端仍会校验
    }
    const ok = await confirm({
      title: t('common.confirmDeleteTitle'),
      message: t('app.list.deleteImpact', {
        name: row.name,
        codes: detail?.code_count ?? 0,
        rules: detail?.rules.length ?? 0,
      }),
      confirmText: t('common.delete'),
      danger: true,
    })
    if (!ok) return
    try {
      await appApi.deleteApp(row.id)
      void toast(t('app.list.deletedToast'))
      await list.load()
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  /* ---------- 新增 / 编辑表单 ---------- */

  const form = reactive<AppFormModel>({...FORM_DEFAULTS})
  const formOpen = ref(false)
  const saving = ref(false)
  const formError = ref<string | null>(null)
  const fieldErrors = ref<Record<string, string>>({})
  const editingId = ref<number | null>(null)
  const editingIcon = ref<IconView | null>(null)
  const conflict = ref<ConflictCheckResult | null>(null)
  const conflictChecking = ref(false)
  const precheck = ref<Precheck | null>(null)
  const prechecking = ref(false)
  const iconProbing = ref(false)
  const iconUploading = ref(false)
  /** 编辑时主规则的 id：冲突检测要排除它自己 */
  const primaryRuleId = ref<number | null>(null)

  const formTitle = computed(() =>
    editingId.value === null ? t('app.list.createApp') : t('app.list.editApp'),
  )

  function fillForm(src: Application) {
    form.code = src.code
    form.name = src.name
    form.group_id = src.group_id ?? 0
    form.description = src.description
    form.show_in_portal = src.show_in_portal
    form.icon_auto_refresh = src.icon_auto_refresh
    form.health_enabled = src.health_enabled
    form.health_path = src.health_path || '/'
    form.access_path = src.access_path ?? ''
    form.target_scheme = src.target_scheme ?? 'http'
    form.target_host = src.target_host ?? ''
    form.target_port = src.target_port === null ? '' : String(src.target_port)
    form.target_path = src.target_path ?? ''
    form.path_mode = src.path_mode ?? 'strip'
  }

  function resetForm() {
    Object.assign(form, FORM_DEFAULTS)
    editingId.value = null
    editingIcon.value = null
    conflict.value = null
    conflictChecking.value = false
    precheck.value = null
    formError.value = null
    fieldErrors.value = {}
    primaryRuleId.value = null
  }

  // 打开抽屉时的表单快照：关闭（遮罩/按钮/Esc）时对比判断有没有改动，有则先确认
  let formSnapshot = '{}'
  function snapshotForm() {
    formSnapshot = JSON.stringify(form)
  }
  const formDirty = computed(() => JSON.stringify(form) !== formSnapshot)

  // [临时诊断] 打开后谁在改表单：打印与快照的差异字段
  watch([form, formOpen], () => {
    if (!formOpen.value) return
    try {
      const snap = JSON.parse(formSnapshot)
      const diff: string[] = []
      for (const key of Object.keys(snap)) {
        if (JSON.stringify((form as Record<string, unknown>)[key]) !== JSON.stringify(snap[key]))
          diff.push(
            `${key}: ${JSON.stringify(snap[key])} → ${JSON.stringify((form as Record<string, unknown>)[key])}`,
          )
      }
      if (diff.length > 0) console.log('[dbg-form]', diff.join(' | '))
    } catch {
      // 快照解析失败时忽略
    }
  })

  function openCreate() {
    resetForm()
    snapshotForm()
    formOpen.value = true
  }

  async function openEdit(row: Application) {
    resetForm()
    editingId.value = row.id
    fillForm(row)
    snapshotForm()
    formOpen.value = true
    // 详情里才有主规则 id（冲突检测要排除自己）与图标的完整探测结果
    try {
      const detail = await appApi.getApp(row.id)
      if (!formOpen.value || editingId.value !== row.id) return
      primaryRuleId.value = detail.rules.find((r) => r.is_primary)?.id ?? null
      // 排除自己再查一次冲突：打开表单时先跑的那次可能还没等到主规则 id
      void runConflictCheck()
      editingIcon.value = {
        appId: row.id,
        icon: detail.icon,
        source: detail.icon_source,
        checkedAt: detail.icon_checked_at,
        status: detail.icon_status,
        error: detail.icon_error,
      }
      fillForm(detail)
      snapshotForm()
    } catch {
      // 详情取不到就按列表行数据编辑
    }
  }

  /* 访问路径 / 目标地址变化后防抖做一次实时冲突检测 */
  let conflictTimer: number | undefined
  let conflictSeq = 0
  watch(
    () => [form.access_path, form.target_host] as const,
    () => {
      if (!formOpen.value) return
      conflict.value = null
      if (!form.access_path.trim()) {
        conflictChecking.value = false
        return
      }
      conflictChecking.value = true
      window.clearTimeout(conflictTimer)
      conflictTimer = window.setTimeout(() => void runConflictCheck(), 400)
    },
  )
  onBeforeUnmount(() => window.clearTimeout(conflictTimer))

  async function runConflictCheck() {
    const seq = ++conflictSeq
    try {
      const res = await proxyRuleApi.checkConflicts({
        access_path: form.access_path.trim(),
        target_host: form.target_host.trim() || undefined,
        exclude_id: primaryRuleId.value,
      })
      if (seq === conflictSeq && formOpen.value) {
        conflict.value = res
        conflictChecking.value = false
      }
    } catch {
      // 检测失败不打断输入：清空结果，保存前会再校验
      if (seq === conflictSeq) {
        conflict.value = null
        conflictChecking.value = false
      }
    }
  }

  const conflictOk = computed(() => {
    if (!form.access_path.trim()) return false
    return conflict.value?.ok ?? false
  })

  /** 本地校验：返回字段级错误（空对象表示通过） */
  function collectErrors(): Record<string, string> {
    const errors: Record<string, string> = {}
    if (!form.name.trim()) errors.name = t('app.list.errNameRequired')
    if (editingId.value === null && !CODE_RE.test(form.code.trim()))
      errors.code = t('app.list.errCodeFormat')
    if (!form.access_path.trim()) errors.access_path = t('app.list.errPathRequired')
    if (!form.target_host.trim()) errors.target_host = t('app.list.errHostRequired')
    const port = Number(form.target_port)
    if (!form.target_port.trim()) errors.target_port = t('app.list.errPortRequired')
    else if (!Number.isInteger(port) || port < 1 || port > 65535)
      errors.target_port = t('app.list.errPortInvalid')
    if (form.health_enabled && !HEALTH_PATH_RE.test(form.health_path.trim()))
      errors.health_path = t('app.list.errHealthPath')
    // 冲突检测没通过（或还没出结果）不允许保存
    if (!errors.access_path && !conflictOk.value)
      errors.access_path = conflictChecking.value
        ? t('app.list.form.conflictChecking')
        : t('app.list.form.conflictBlocked')
    return errors
  }

  // 点过保存后输入实时跟随：改对了红字立即消失，改错了换成新的提示
  watch(form, () => {
    if (Object.keys(fieldErrors.value).length > 0 && !saving.value)
      fieldErrors.value = collectErrors()
  })

  function runPrecheck() {
    const port = Number(form.target_port)
    if (!form.target_host.trim() || !Number.isInteger(port) || port < 1 || port > 65535) {
      void toast(t('app.list.precheckNeedTarget'), 'info')
      return
    }
    prechecking.value = true
    precheck.value = null
    proxyRuleApi
      .precheck({
        target_scheme: form.target_scheme,
        target_host: form.target_host.trim(),
        target_port: port,
        target_path: form.target_path.trim() || null,
      })
      .then((res) => {
        precheck.value = res
      })
      .catch((err) => {
        void toast(errorText(err), 'error')
      })
      .finally(() => {
        prechecking.value = false
      })
  }

  async function submitForm() {
    const errors = collectErrors()
    fieldErrors.value = errors
    if (Object.keys(errors).length > 0) {
      nextTick(revealFirstError) // 滚动并聚焦到第一个出错字段
      return
    }

    saving.value = true
    formError.value = null
    const port = Number(form.target_port)
    const payload: AppInput = {
      code: form.code.trim(),
      name: form.name.trim(),
      group_id: form.group_id || null,
      description: form.description.trim(),
      show_in_portal: form.show_in_portal,
      icon_auto_refresh: form.icon_auto_refresh,
      health_enabled: form.health_enabled,
      health_path: form.health_path.trim() || '/',
      rule: {
        access_path: form.access_path.trim(),
        target_scheme: form.target_scheme,
        target_host: form.target_host.trim(),
        target_port: port,
        target_path: form.target_path.trim() || null,
        path_mode: form.path_mode,
      },
    }
    try {
      const id = editingId.value
      const isCreate = id === null
      const saved = isCreate ? await appApi.createApp(payload) : await appApi.updateApp(id, payload)
      void toast(t(isCreate ? 'app.list.createdToast' : 'common.success'))
      // 返回的预检结果只是提示，不阻止保存
      const pc = saved.precheck
      if (pc) {
        if (pc.reachable) void toast(t('app.list.precheckOk', {ms: pc.latency_ms ?? 0}), 'info')
        else void toast(t('app.list.precheckFail', {error: pc.error ?? ''}), 'info')
      }
      formOpen.value = false
      await list.load()
    } catch (err) {
      formError.value = errorText(err)
      const merged: Record<string, string> = {...fieldErrors.value}
      for (const [key, message] of Object.entries(toFieldErrors(err))) {
        merged[key.replace(/^rule\./, '')] ??= message
      }
      fieldErrors.value = merged
    } finally {
      saving.value = false
    }
  }

  /* 图标栏：重新探测与上传（只在编辑态可用） */
  function applyProbeResult(
    icon: string,
    source: IconSource,
    checkedAt: TimeString,
    status: IconStatus | null,
    error: string | null,
  ) {
    editingIcon.value = {
      appId: editingId.value ?? 0,
      icon,
      source,
      checkedAt,
      status,
      error,
    }
  }

  async function probeFormIcon() {
    const id = editingId.value
    if (id === null) {
      void toast(t('app.list.iconNeedSave'), 'info')
      return
    }
    iconProbing.value = true
    try {
      const res = await appApi.probeIcon(id)
      applyProbeResult(res.icon, res.icon_source, res.icon_checked_at, res.status, res.icon_error)
      const okTone = res.status === 'ok' || res.status === 'unchanged'
      void toast(
        t('app.list.probeDone', {status: dictLabel('iconStatus', res.status)}),
        okTone ? 'success' : 'info',
      )
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      iconProbing.value = false
    }
  }

  async function onIconFile(file: File) {
    const id = editingId.value
    if (id === null) {
      void toast(t('app.list.iconNeedSave'), 'info')
      return
    }
    if (!['image/png', 'image/jpeg', 'image/svg+xml'].includes(file.type)) {
      void toast(t('app.list.iconBadType'), 'error')
      return
    }
    if (file.size > 256 * 1024) {
      void toast(t('app.list.iconTooLarge'), 'error')
      return
    }
    iconUploading.value = true
    try {
      const res = await appApi.uploadIcon(id, file)
      applyProbeResult(
        res.icon,
        res.icon_source,
        res.icon_checked_at,
        res.icon_status,
        res.icon_error,
      )
      void toast(t('common.success'))
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      iconUploading.value = false
    }
  }

  onMounted(() => {
    void loadGroups()
    void list.load()
    // 工作台的快捷入口：?create=1 直接打开新增表单
    if (route.query.create === '1') openCreate()
  })

  return {
    query: list.query,
    rows: list.rows,
    total: list.total,
    loading: list.loading,
    refreshing: list.refreshing,
    finished: list.finished,
    error: list.error,
    page: list.page,
    pageSize: list.pageSize,
    groupOptions,
    formGroupOptions,
    enabledCount,
    disabledCount,
    canCreate,
    canUpdate,
    canEnable,
    canDelete,
    canCheck,
    reload: list.load,
    search: list.search,
    reset: list.reset,
    loadMore: list.loadMore,
    refresh: list.refresh,
    proxyLink,
    toggleActive,
    checkHealthNow,
    probeRowIcon,
    askDelete,
    formOpen,
    formTitle,
    saving,
    formError,
    fieldErrors,
    form,
    editingId,
    editingIcon,
    conflict,
    conflictChecking,
    precheck,
    prechecking,
    iconProbing,
    iconUploading,
    openCreate,
    openEdit,
    resetForm,
    formDirty,
    submitForm,
    runPrecheck,
    probeFormIcon,
    onIconFile,
  }
}
