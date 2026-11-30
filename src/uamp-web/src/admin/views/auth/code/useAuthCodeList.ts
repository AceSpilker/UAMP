// 授权码管理页的全部逻辑：列表检索与分页、生成（系统生成 / 自定义，自定义规则在前端就地校验）、
// 结果弹窗与重新生成、编辑、延期（过去时间即提前失效）、提前失效、重新签发、强制下线（单个 / 全部）、
// 启停、删除与会话列表。状态由 index.vue 持有，两份视图共用。
import {computed, nextTick, onMounted, reactive, ref, watch} from 'vue'
import type {ComputedRef, Ref, WritableComputedRef} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {appApi} from '@/api/admin/app'
import {authCodeApi} from '@/api/admin/authCode'
import {configApi} from '@/api/admin/config'
import {useListPage} from '@/composables/useListPage'
import {usePermission} from '@/composables/usePermission'
import {formatDuration} from '@/composables/useLocaleFormat'
import {i18n} from '@/i18n'
import {errorText, fieldErrors} from '@/i18n/errors'
import {confirm, revealFirstError, toast} from '@/ui/feedback'
import {normalizeAuthCode} from '@/utils/authCode'
import {beijingNow, parseTime, TIME_FORMAT} from '@/utils/time'
import type {AppTreeGroup} from '@/utils/appTree'
import type {
  AuthCode,
  AuthCodeInput,
  AuthCodeKind,
  AuthCodeStatus,
  AuthCodesGenerated,
  PageQuery,
  SessionInfo,
} from '@/types'

/** 检索条件（值都是字符串，地址栏恢复后类型不变） */
export interface CodeQuery {
  keyword: string
  status: string
  start_time: string
  end_time: string
}

/** 是否含 n 个连续递增 / 递减的字符（与服务端 hasRun 同规则），如 1234、ABCD、DCBA */
function hasRun(text: string, n = 4): boolean {
  const steps: number[] = []
  for (let i = 1; i < text.length; i++) steps.push(text.charCodeAt(i) - text.charCodeAt(i - 1))
  for (let i = 0; i + n - 2 < steps.length; i++) {
    const step = steps[i]
    if (step === 0) continue
    let all = true
    for (let k = 1; k <= n - 2; k++) {
      if (steps[i + k] !== step) {
        all = false
        break
      }
    }
    if (all) return true
  }
  return false
}

/** 自定义授权码的本地校验：返回语言包键，'' 表示还没输入，null 表示通过 */
export function customCodeError(raw: string): string | null {
  const code = normalizeAuthCode(raw)
  if (!code) return ''
  if (code.length < 8 || code.length > 32) return 'auth.code.ruleLength'
  if (!/[A-Z]/.test(code) || !/[0-9]/.test(code)) return 'auth.code.ruleLetterDigit'
  if (/(.)\1{3}/.test(code)) return 'auth.code.ruleRepeat'
  if (hasRun(code)) return 'auth.code.ruleRun'
  return null
}

function toListQuery(q: CodeQuery & PageQuery) {
  return {
    keyword: q.keyword,
    status: (q.status || '') as AuthCodeStatus | '',
    start_time: q.start_time,
    end_time: q.end_time,
    page: q.page,
    page_size: q.page_size,
  }
}

/** 生成表单的数据（数值字段用字符串承载输入） */
export interface GenFormModel {
  kind: AuthCodeKind
  prefix: string
  count: string
  custom: string
  name: string
  remark: string
  durationPreset: number // 0 = 自定义分钟数
  customMinutes: string
  start_at: string
  expire_at: string
  max_usage: string
  max_concurrent: string
  app_ids: number[]
  enable_now: boolean
}

export interface EditFormModel {
  name: string
  remark: string
  start_at: string
  expire_at: string
  max_usage: string
  max_concurrent: string
  session_duration_minutes: string
}

/** 会话时长快捷档（分钟），0 表示自定义 */
export const DURATION_PRESETS = [120, 720, 1440, 10080, 43200] as const

export interface AuthCodePageState {
  query: CodeQuery
  rows: Ref<AuthCode[]>
  total: Ref<number>
  loading: Ref<boolean>
  refreshing: Ref<boolean>
  finished: Ref<boolean>
  error: Ref<string | null>
  page: WritableComputedRef<number>
  pageSize: WritableComputedRef<number>
  statusOptions: ComputedRef<{label: string; value: string}[]>
  /** 工具栏的"正常"计数（当前已加载的行；接口没有全量聚合，分页时只统计当前页） */
  activeCount: ComputedRef<number>
  /** 工具栏的"7 天内过期"计数：状态正常且结束时间落在未来 7 天内 */
  expiringCount: ComputedRef<number>
  canCreate: ComputedRef<boolean>
  canUpdate: ComputedRef<boolean>
  canExtend: ComputedRef<boolean>
  canReissue: ComputedRef<boolean>
  canRevoke: ComputedRef<boolean>
  canEnable: ComputedRef<boolean>
  canDelete: ComputedRef<boolean>
  canAssign: ComputedRef<boolean>
  reload: () => Promise<void>
  search: () => Promise<void>
  reset: () => Promise<void>
  loadMore: () => Promise<void>
  refresh: () => Promise<void>
  /* 行内操作 */
  toggleActive: (row: AuthCode) => Promise<void>
  askDelete: (row: AuthCode) => Promise<void>
  expireNow: (row: AuthCode) => Promise<void>
  kickAll: (row: AuthCode) => Promise<void>
  assignLink: (row: AuthCode) => void
  /* 生成 */
  genOpen: Ref<boolean>
  mayCloseGen: (done?: () => void) => Promise<boolean>
  genSaving: Ref<boolean>
  genError: Ref<string | null>
  genFieldErrors: Ref<Record<string, string>>
  genForm: GenFormModel
  appGroups: Ref<AppTreeGroup[]>
  customEnabled: Ref<boolean>
  prefixDefault: Ref<string>
  durationOptions: ComputedRef<{label: string; value: number}[]>
  genDurationMinutes: ComputedRef<number>
  genCustomError: ComputedRef<string | null>
  genCustomHint: ComputedRef<string>
  openGenerate: () => void
  submitGenerate: () => Promise<void>
  /* 结果弹窗（明文只展示一次） */
  revealOpen: Ref<boolean>
  revealCodes: Ref<{id: number; code: string}[]>
  revealKind: Ref<AuthCodeKind>
  revealName: Ref<string>
  revealValidUntil: Ref<string | null>
  revealConcurrent: Ref<number>
  revealDuration: Ref<number>
  revealRegenerable: Ref<boolean>
  revealRegenerating: Ref<boolean>
  regenerate: () => Promise<void>
  /* 编辑 */
  editOpen: Ref<boolean>
  editSaving: Ref<boolean>
  editError: Ref<string | null>
  editFieldErrors: Ref<Record<string, string>>
  editForm: EditFormModel
  openEdit: (row: AuthCode) => void
  submitEdit: () => Promise<void>
  /* 延期 */
  extendOpen: Ref<boolean>
  mayCloseExtend: (done?: () => void) => Promise<boolean>
  extendSaving: Ref<boolean>
  extendForm: {expire_at: string}
  extendFieldErrors: Ref<Record<string, string>>
  extendTitle: ComputedRef<string>
  openExtend: (row: AuthCode) => void
  submitExtend: () => Promise<void>
  /* 重新签发 */
  reissueOpen: Ref<boolean>
  mayCloseReissue: (done?: () => void) => Promise<boolean>
  reissueSaving: Ref<boolean>
  reissueError: Ref<string | null>
  reissueFieldErrors: Ref<Record<string, string>>
  reissueForm: {kind: AuthCodeKind; code: string}
  reissueCustomError: ComputedRef<string | null>
  openReissue: (row: AuthCode) => void
  submitReissue: () => Promise<void>
  /* 会话列表 */
  sessOpen: Ref<boolean>
  sessCode: Ref<AuthCode | null>
  sessStatus: Ref<'active' | 'all'>
  sessRows: Ref<SessionInfo[]>
  sessLoading: Ref<boolean>
  sessError: Ref<string | null>
  openSessions: (row: AuthCode) => void
  setSessStatus: (value: 'active' | 'all') => void
  revokeOne: (session: SessionInfo) => Promise<void>
}

export function useAuthCodeList(): AuthCodePageState {
  const route = useRoute()
  const router = useRouter()
  const {can} = usePermission()
  const t = i18n.global.t

  const list = useListPage<AuthCode, CodeQuery>({
    fetcher: async (q) => {
      const data = await authCodeApi.list(toListQuery(q))
      return {list: data.list, total: data.total}
    },
    defaults: {keyword: '', status: '', start_time: '', end_time: ''},
    sync: true,
  })

  const canCreate = computed(() => can('auth:code:create'))
  const canUpdate = computed(() => can('auth:code:update'))
  const canExtend = computed(() => can('auth:code:extend'))
  const canReissue = computed(() => can('auth:code:reissue'))
  const canRevoke = computed(() => can('auth:code:revoke-session'))
  const canEnable = computed(() => can('auth:code:enable'))
  const canDelete = computed(() => can('auth:code:delete'))
  const canAssign = computed(() => can('auth:code:assign'))

  // 状态筛选项：接口的 status 是实时计算后的六个取值
  const statusOptions = computed(() =>
    (
      ['active', 'pending', 'not_started', 'expired', 'exhausted', 'disabled'] as AuthCodeStatus[]
    ).map((v) => ({label: t(`common.status.code.${v}`), value: v})),
  )

  /** 工具栏计数：按已加载的行统计（接口没有全量聚合，多页时只是当前页的计数） */
  const activeCount = computed(() => list.rows.value.filter((r) => r.status === 'active').length)
  const expiringCount = computed(() => {
    const now = beijingNow()
    const limit = now.add(7, 'day')
    return list.rows.value.filter((r) => {
      if (r.status !== 'active' || !r.expire_at) return false
      const end = parseTime(r.expire_at)
      return end !== null && end.isAfter(now) && !end.isAfter(limit)
    }).length
  })

  /** 就地替换一行 */
  function replaceRow(updated: AuthCode) {
    const idx = list.rows.value.findIndex((r) => r.id === updated.id)
    if (idx >= 0) list.rows.value[idx] = updated
  }

  async function toggleActive(row: AuthCode) {
    if (!canEnable.value) return
    if (row.status === 'active') {
      const ok = await confirm({
        title: t('auth.code.disableTitle'),
        message: t('auth.code.disableImpact', {n: row.online_sessions, name: row.name}),
        confirmText: t('common.disable'),
        danger: true,
      })
      if (!ok) return
      try {
        replaceRow(await authCodeApi.disable(row.id))
        void toast(t('auth.code.disabledToast'))
      } catch (err) {
        void toast(errorText(err), 'error')
      }
      return
    }
    try {
      replaceRow(await authCodeApi.enable(row.id))
      void toast(t('auth.code.enabledToast'))
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  async function askDelete(row: AuthCode) {
    const ok = await confirm({
      title: t('common.confirmDeleteTitle'),
      message: t('auth.code.deleteImpact', {name: row.name, n: row.online_sessions}),
      confirmText: t('common.delete'),
      danger: true,
    })
    if (!ok) return
    try {
      await authCodeApi.remove(row.id)
      void toast(t('auth.code.deletedToast'))
      await list.load()
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  /** 提前失效：把结束时间设为当前时间（北京时间字符串，由本机时钟按东八区算） */
  async function expireNow(row: AuthCode) {
    const ok = await confirm({
      title: t('auth.code.expireTitle'),
      message: t('auth.code.expireImpact', {n: row.online_sessions, name: row.name}),
      confirmText: t('auth.code.expireNow'),
      danger: true,
    })
    if (!ok) return
    try {
      replaceRow(await authCodeApi.extend(row.id, beijingNow().format(TIME_FORMAT)))
      void toast(t('auth.code.expiredToast'))
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  async function kickAll(row: AuthCode) {
    const ok = await confirm({
      title: t('auth.code.kickTitle'),
      message: t('auth.code.kickImpact', {n: row.online_sessions}),
      confirmText: t('auth.code.kickNow'),
      danger: true,
    })
    if (!ok) return
    try {
      const res = await authCodeApi.revokeSessions(row.id)
      void toast(t('auth.code.kickedToast', {n: res.revoked}))
      await list.load()
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  function assignLink(row: AuthCode) {
    void router.push({path: '/admin/auth/assign', query: {code: String(row.id)}})
  }

  /* ---------- 生成授权码 ---------- */

  const genForm = reactive<GenFormModel>({
    kind: 'generated',
    prefix: '',
    count: '1',
    custom: '',
    name: '',
    remark: '',
    durationPreset: 10080,
    customMinutes: '',
    start_at: '',
    expire_at: '',
    max_usage: '0',
    max_concurrent: '0',
    app_ids: [],
    enable_now: false,
  })
  const genOpen = ref(false)
  const genSaving = ref(false)
  // 打开时的表单快照：关闭时对比判断有没有改动（点遮罩关闭时的确认依据）
  let genSnapshot = ''
  const genSnapshotNow = () => JSON.stringify(genForm)
  async function mayCloseGen(): Promise<boolean> {
    if (JSON.stringify(genForm) === genSnapshot) return true
    return confirm({
      title: t('common.unsavedTitle'),
      message: t('common.unsavedConfirm'),
      confirmText: t('common.discard'),
      cancelText: t('common.cancel'),
      danger: true,
    })
  }
  const genError = ref<string | null>(null)
  const genFieldErrors = ref<Record<string, string>>({})
  const appGroups = ref<AppTreeGroup[]>([])
  const customEnabled = ref(true)
  const prefixDefault = ref('')

  const durationOptions = computed(() => [
    ...DURATION_PRESETS.map((v) => ({label: formatDuration(v), value: v})),
    {label: t('auth.field.durationCustom'), value: 0},
  ])

  const genDurationMinutes = computed(() => {
    if (genForm.durationPreset !== 0) return genForm.durationPreset
    const n = Number(genForm.customMinutes)
    return Number.isInteger(n) && n > 0 ? n : 0
  })

  const genCustomError = computed(() => customCodeError(genForm.custom))

  const genCustomHint = computed(() => {
    if (!genForm.custom.trim()) return t('auth.code.customHintEmpty')
    const err = genCustomError.value
    if (err) return t(err)
    return t('auth.code.customHintOk', {code: normalizeAuthCode(genForm.custom)})
  })

  /** 系统参数里的授权码策略：自定义开关与前缀默认值（没有参数权限时按"允许"处理） */
  async function loadCodePolicy() {
    if (!can('system:config:view')) return
    try {
      const {groups: configGroups} = await configApi.list()
      const items = configGroups.flatMap((g) => g.items)
      const custom = items.find((i) => i.config_key === 'authcode.custom_enabled')
      if (custom)
        customEnabled.value = custom.config_value === true || custom.config_value === 'true'
      const prefix = items.find((i) => i.config_key === 'authcode.prefix')
      if (prefix && typeof prefix.config_value === 'string')
        prefixDefault.value = prefix.config_value
    } catch {
      // 取不到策略就保持默认
    }
  }

  /** 生成表单的"授权应用"树：全部分组的应用，停用的置灰 */
  async function loadAppTree() {
    if (appGroups.value.length > 0) return
    try {
      const data = await appApi.listApps({page: 1, page_size: 100})
      const map = new Map<number | null, AppTreeGroup>()
      for (const a of data.list) {
        let g = map.get(a.group_id)
        if (!g) {
          g = {id: a.group_id, name: a.group_name || t('app.group.ungrouped'), apps: []}
          map.set(a.group_id, g)
        }
        g.apps.push({id: a.id, name: a.name, disabled: !a.is_active})
      }
      appGroups.value = [...map.values()]
    } catch {
      appGroups.value = []
    }
  }

  function openGenerate() {
    genForm.kind = 'generated'
    genForm.prefix = prefixDefault.value
    genForm.count = '1'
    genForm.custom = ''
    genForm.name = ''
    genForm.remark = ''
    genForm.durationPreset = 10080
    genForm.customMinutes = ''
    genForm.start_at = ''
    genForm.expire_at = ''
    genForm.max_usage = '0'
    genForm.max_concurrent = '0'
    genForm.app_ids = []
    genForm.enable_now = false
    genError.value = null
    genFieldErrors.value = {}
    genOpen.value = true
    genSnapshot = genSnapshotNow()
    void loadAppTree()
  }

  function showReveal(res: AuthCodesGenerated, kind: AuthCodeKind) {
    revealCodes.value = res.codes
    revealIds = res.codes.map((c) => c.id)
    revealKind.value = kind
    revealName.value = genForm.name.trim()
    revealValidUntil.value = genForm.expire_at || null
    revealConcurrent.value = Number(genForm.max_concurrent) || 0
    revealDuration.value = genDurationMinutes.value
    revealRegenerable.value = kind === 'generated'
    revealOpen.value = true
  }

  /** 生成表单的本地校验：返回字段级错误（空对象表示通过） */
  function collectGenErrors(): Record<string, string> {
    const errors: Record<string, string> = {}
    if (!genForm.name.trim()) errors.name = t('auth.code.errNameRequired')
    if (genForm.kind === 'custom' && customCodeError(genForm.custom) !== null)
      errors.custom = t(genCustomError.value || 'auth.code.ruleLength')
    if (genForm.durationPreset === 0 && genDurationMinutes.value === 0)
      errors.customMinutes = t('auth.code.errDuration')
    if (genForm.kind === 'generated') {
      const count = Number(genForm.count)
      if (!Number.isInteger(count) || count < 1 || count > 100)
        errors.count = t('auth.code.errCount')
    }
    return errors
  }

  // 点过保存后输入实时跟随：改对了红字立即消失，改错了换成新的提示
  watch(genForm, () => {
    if (Object.keys(genFieldErrors.value).length > 0 && !genSaving.value)
      genFieldErrors.value = collectGenErrors()
  })

  async function submitGenerate() {
    const errors = collectGenErrors()
    genFieldErrors.value = errors
    if (Object.keys(errors).length > 0) {
      nextTick(revealFirstError) // 滚动并聚焦到第一个出错字段
      return
    }

    genSaving.value = true
    genError.value = null
    const payload: AuthCodeInput = {
      kind: genForm.kind,
      name: genForm.name.trim(),
      remark: genForm.remark.trim() || undefined,
      start_at: genForm.start_at || undefined,
      expire_at: genForm.expire_at || undefined,
      max_usage: Number(genForm.max_usage) || 0,
      max_concurrent_sessions: Number(genForm.max_concurrent) || 0,
      session_duration_minutes: genDurationMinutes.value,
      app_ids: genForm.app_ids.length > 0 ? genForm.app_ids : undefined,
      enable_now: genForm.enable_now,
    }
    if (genForm.kind === 'generated') {
      payload.prefix = normalizeAuthCode(genForm.prefix) || undefined
      payload.count = Number(genForm.count) || 1
    } else {
      payload.code = normalizeAuthCode(genForm.custom)
    }
    try {
      const res = await authCodeApi.generate(payload)
      genOpen.value = false
      showReveal(res, genForm.kind)
      await list.load()
    } catch (err) {
      genError.value = errorText(err)
    } finally {
      genSaving.value = false
    }
  }

  /* ---------- 结果弹窗（明文只展示一次） ---------- */

  const revealOpen = ref(false)
  const revealCodes = ref<{id: number; code: string}[]>([])
  const revealKind = ref<AuthCodeKind>('generated')
  const revealName = ref('')
  const revealValidUntil = ref<string | null>(null)
  const revealConcurrent = ref(0)
  const revealDuration = ref(0)
  const revealRegenerable = ref(false)
  const revealRegenerating = ref(false)
  /** 这一批的 id：重新生成时要作废它们 */
  let revealIds: number[] = []

  async function regenerate() {
    if (revealRegenerating.value) return
    revealRegenerating.value = true
    try {
      const res = await authCodeApi.reissueBatch({ids: revealIds, kind: 'generated'})
      revealCodes.value = res.codes
      revealIds = res.codes.map((c) => c.id)
      void toast(t('component.reveal.regenerated'))
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      revealRegenerating.value = false
    }
  }

  /* ---------- 编辑 ---------- */

  const editForm = reactive<EditFormModel>({
    name: '',
    remark: '',
    start_at: '',
    expire_at: '',
    max_usage: '0',
    max_concurrent: '0',
    session_duration_minutes: '10080',
  })
  const editOpen = ref(false)
  const editSaving = ref(false)
  const editError = ref<string | null>(null)
  const editFieldErrors = ref<Record<string, string>>({})
  let editId: number | null = null

  function openEdit(row: AuthCode) {
    editId = row.id
    editForm.name = row.name
    editForm.remark = row.remark ?? ''
    editForm.start_at = row.start_at ?? ''
    editForm.expire_at = row.expire_at ?? ''
    editForm.max_usage = String(row.max_usage)
    editForm.max_concurrent = String(row.max_concurrent_sessions)
    editForm.session_duration_minutes = String(row.session_duration_minutes)
    editError.value = null
    editFieldErrors.value = {}
    editOpen.value = true
  }

  /** 编辑表单的本地校验：返回字段级错误（空对象表示通过） */
  function collectEditErrors(): Record<string, string> {
    const errors: Record<string, string> = {}
    if (!editForm.name.trim()) errors.name = t('auth.code.errNameRequired')
    const duration = Number(editForm.session_duration_minutes)
    if (!Number.isInteger(duration) || duration <= 0)
      errors.session_duration_minutes = t('auth.code.errDuration')
    const maxUsage = Number(editForm.max_usage)
    if (!Number.isInteger(maxUsage) || maxUsage < 0) errors.max_usage = t('auth.code.errNumber')
    const maxConcurrent = Number(editForm.max_concurrent)
    if (!Number.isInteger(maxConcurrent) || maxConcurrent < 0)
      errors.max_concurrent = t('auth.code.errNumber')
    if (editForm.start_at && editForm.expire_at && editForm.expire_at <= editForm.start_at)
      errors.expire_at = t('auth.code.errRange')
    return errors
  }

  // 点过保存后输入实时跟随：改对了红字立即消失，改错了换成新的提示
  watch(editForm, () => {
    if (Object.keys(editFieldErrors.value).length > 0 && !editSaving.value)
      editFieldErrors.value = collectEditErrors()
  })

  async function submitEdit() {
    if (editId === null) return
    const errors = collectEditErrors()
    editFieldErrors.value = errors
    if (Object.keys(errors).length > 0) {
      nextTick(revealFirstError) // 滚动并聚焦到第一个出错字段
      return
    }

    editSaving.value = true
    editError.value = null
    const duration = Number(editForm.session_duration_minutes)
    const maxUsage = Number(editForm.max_usage)
    const maxConcurrent = Number(editForm.max_concurrent)
    try {
      const updated = await authCodeApi.update(editId, {
        name: editForm.name.trim(),
        remark: editForm.remark.trim() || null,
        start_at: editForm.start_at || null,
        expire_at: editForm.expire_at || null,
        max_usage: maxUsage,
        max_concurrent_sessions: maxConcurrent,
        session_duration_minutes: duration,
      })
      replaceRow(updated)
      void toast(t('common.success'))
      editOpen.value = false
    } catch (err) {
      editError.value = errorText(err)
      const merged: Record<string, string> = {...editFieldErrors.value}
      for (const [key, message] of Object.entries(fieldErrors(err))) {
        merged[key] ??= message
      }
      editFieldErrors.value = merged
    } finally {
      editSaving.value = false
    }
  }

  /* ---------- 延期 ---------- */

  const extendOpen = ref(false)
  const extendSaving = ref(false)
  const extendForm = reactive({expire_at: ''})
  const extendFieldErrors = ref<Record<string, string>>({})
  let extendId: number | null = null
  const extendTitle = computed(() => t('auth.code.extendTitle'))

  let extendSnapshot = ''
  async function mayCloseExtend(): Promise<boolean> {
    if (extendForm.expire_at === extendSnapshot) return true
    return confirm({
      title: t('common.unsavedTitle'),
      message: t('common.unsavedConfirm'),
      confirmText: t('common.discard'),
      cancelText: t('common.cancel'),
      danger: true,
    })
  }

  function openExtend(row: AuthCode) {
    extendId = row.id
    extendForm.expire_at = row.expire_at ?? ''
    extendSnapshot = extendForm.expire_at
    extendFieldErrors.value = {}
    extendOpen.value = true
  }

  // 改时间就清掉上次的错误提示
  watch(
    () => extendForm.expire_at,
    () => {
      extendFieldErrors.value = {}
    },
  )

  async function submitExtend() {
    if (extendId === null) return
    extendSaving.value = true
    try {
      // 清空 = 永久有效；改到当前时间之前即提前失效
      const updated = await authCodeApi.extend(extendId, extendForm.expire_at || null)
      replaceRow(updated)
      void toast(t('auth.code.extendedToast'))
      extendOpen.value = false
    } catch (err) {
      // 时间格式这类参数错误就地显示在时间字段下方，其余仍走 toast
      const fields = fieldErrors(err)
      if (Object.keys(fields).length > 0) extendFieldErrors.value = fields
      else void toast(errorText(err), 'error')
    } finally {
      extendSaving.value = false
    }
  }

  /* ---------- 重新签发 ---------- */

  const reissueOpen = ref(false)
  const reissueSaving = ref(false)
  const reissueError = ref<string | null>(null)
  const reissueFieldErrors = ref<Record<string, string>>({})
  const reissueForm = reactive<{kind: AuthCodeKind; code: string}>({kind: 'generated', code: ''})
  let reissueFor: AuthCode | null = null

  const reissueCustomError = computed(() => customCodeError(reissueForm.code))

  let reissueSnapshot = ''
  async function mayCloseReissue(): Promise<boolean> {
    if (JSON.stringify(reissueForm) === reissueSnapshot) return true
    return confirm({
      title: t('common.unsavedTitle'),
      message: t('common.unsavedConfirm'),
      confirmText: t('common.discard'),
      cancelText: t('common.cancel'),
      danger: true,
    })
  }

  function openReissue(row: AuthCode) {
    reissueFor = row
    reissueForm.kind = 'generated'
    reissueForm.code = ''
    reissueSnapshot = JSON.stringify(reissueForm)
    reissueError.value = null
    reissueFieldErrors.value = {}
    reissueOpen.value = true
  }

  // 改自定义码就清掉上次的错误提示
  watch(
    () => reissueForm.code,
    () => {
      reissueFieldErrors.value = {}
    },
  )

  async function submitReissue() {
    const row = reissueFor
    if (!row) return
    if (reissueForm.kind === 'custom' && customCodeError(reissueForm.code) !== null) {
      // 自定义码不合规：红字就地显示在输入框下方
      reissueFieldErrors.value = {code: t(reissueCustomError.value || 'auth.code.ruleLength')}
      return
    }
    const ok = await confirm({
      title: t('auth.code.reissueTitle'),
      message: t('auth.code.reissueImpact', {n: row.online_sessions, name: row.name}),
      confirmText: t('auth.code.reissueNow'),
      danger: true,
    })
    if (!ok) return
    reissueSaving.value = true
    reissueError.value = null
    try {
      const res = await authCodeApi.reissue(
        row.id,
        reissueForm.kind === 'custom'
          ? {kind: 'custom', code: normalizeAuthCode(reissueForm.code)}
          : {kind: 'generated'},
      )
      revealCodes.value = [{id: res.id, code: res.code}]
      revealIds = [res.id]
      revealKind.value = res.kind
      revealName.value = row.name
      revealValidUntil.value = row.expire_at
      revealConcurrent.value = row.max_concurrent_sessions
      revealDuration.value = row.session_duration_minutes
      revealRegenerable.value = false
      reissueOpen.value = false
      revealOpen.value = true
      await list.load()
    } catch (err) {
      reissueError.value = errorText(err)
    } finally {
      reissueSaving.value = false
    }
  }

  /* ---------- 会话列表 ---------- */

  const sessOpen = ref(false)
  const sessCode = ref<AuthCode | null>(null)
  const sessStatus = ref<'active' | 'all'>('active')
  const sessRows = ref<SessionInfo[]>([])
  const sessLoading = ref(false)
  const sessError = ref<string | null>(null)

  function openSessions(row: AuthCode) {
    sessCode.value = row
    sessStatus.value = 'active'
    sessRows.value = []
    sessOpen.value = true
    void loadSessions()
  }

  async function loadSessions() {
    const code = sessCode.value
    if (!code) return
    sessLoading.value = true
    sessError.value = null
    try {
      const data = await authCodeApi.listSessions(code.id, {
        status: sessStatus.value,
        page: 1,
        page_size: 100,
      })
      sessRows.value = data.list
    } catch (err) {
      sessError.value = errorText(err)
      sessRows.value = []
    } finally {
      sessLoading.value = false
    }
  }

  function setSessStatus(value: 'active' | 'all') {
    sessStatus.value = value
    void loadSessions()
  }

  async function revokeOne(session: SessionInfo) {
    const code = sessCode.value
    if (!code) return
    const ok = await confirm({
      title: t('auth.code.kickTitle'),
      message: t('auth.code.kickOneImpact'),
      confirmText: t('auth.code.kickNow'),
      danger: true,
    })
    if (!ok) return
    try {
      const res = await authCodeApi.revokeSessions(code.id, session.id)
      void toast(t('auth.code.kickedToast', {n: res.revoked}))
      await loadSessions()
      void list.load()
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  onMounted(() => {
    void list.load()
    void loadCodePolicy()
    if (canCreate.value) void loadAppTree()
    // 工作台的快捷入口：?create=1 直接打开生成表单
    if (route.query.create === '1') openGenerate()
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
    statusOptions,
    activeCount,
    expiringCount,
    canCreate,
    canUpdate,
    canExtend,
    canReissue,
    canRevoke,
    canEnable,
    canDelete,
    canAssign,
    reload: list.load,
    search: list.search,
    reset: list.reset,
    loadMore: list.loadMore,
    refresh: list.refresh,
    toggleActive,
    askDelete,
    expireNow,
    kickAll,
    assignLink,
    genOpen,
    mayCloseGen,
    genSaving,
    genError,
    genFieldErrors,
    genForm,
    appGroups,
    customEnabled,
    prefixDefault,
    durationOptions,
    genDurationMinutes,
    genCustomError,
    genCustomHint,
    openGenerate,
    submitGenerate,
    revealOpen,
    revealCodes,
    revealKind,
    revealName,
    revealValidUntil,
    revealConcurrent,
    revealDuration,
    revealRegenerable,
    revealRegenerating,
    regenerate,
    editOpen,
    editSaving,
    editError,
    editFieldErrors,
    editForm,
    openEdit,
    submitEdit,
    extendOpen,
    mayCloseExtend,
    extendSaving,
    extendForm,
    extendFieldErrors,
    extendTitle,
    openExtend,
    submitExtend,
    reissueOpen,
    mayCloseReissue,
    reissueSaving,
    reissueError,
    reissueFieldErrors,
    reissueForm,
    reissueCustomError,
    openReissue,
    submitReissue,
    sessOpen,
    sessCode,
    sessStatus,
    sessRows,
    sessLoading,
    sessError,
    openSessions,
    setSessStatus,
    revokeOne,
  }
}
