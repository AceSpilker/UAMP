// 访问日志页的全部逻辑：分页列表（时间范围必填，默认最近 7 天 = recent_hours 168）、筛选、会话跳查、Excel 导出。
import {computed, onMounted, ref, type ComputedRef, type Ref} from 'vue'
import {appApi} from '@/api/admin/app'
import {logApi} from '@/api/admin/log'
import {errorText} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {useListPage} from '@/composables/useListPage'
import {usePermission} from '@/composables/usePermission'
import {dictOptions} from '@/utils/dict'
import {exportFilename, saveBlob} from '@/utils/download'
import {toast} from '@/ui/feedback'
import type {Tone} from '@/utils/dict'
import type {AccessLog, AccessLogQuery, AccessResult, PageQuery} from '@/types'

/** 时间范围快捷项：value → recent_hours（小时） */
const PRESET_HOURS: Record<string, number> = {h1: 1, h24: 24, d7: 168, d30: 720}

/** 页面自己的筛选条件形状：接口字段 + 预设项（preset 只在前端与地址栏里用，不发给后端） */
export interface AccessLogQueryState {
  recent_hours: number | ''
  start_time: string
  end_time: string
  application_id: number | ''
  session_id: string
  ip: string
  status_code: number | '' | null
  method: string
  path: string
  result: AccessResult | ''
  preset: string
}

const DEFAULTS: AccessLogQueryState = {
  recent_hours: 168,
  start_time: '',
  end_time: '',
  application_id: '',
  session_id: '',
  ip: '',
  status_code: '',
  method: '',
  path: '',
  result: '',
  preset: 'd7',
}

/** 请求参数：只带接口认识的字段；'' / null 由请求层的 cleanParams 统一去掉 */
function buildQuery(q: AccessLogQueryState): AccessLogQuery {
  const appId = typeof q.application_id === 'number' ? q.application_id : Number(q.application_id)
  const statusCode = typeof q.status_code === 'number' ? q.status_code : Number(q.status_code)
  return {
    recent_hours: typeof q.recent_hours === 'number' ? q.recent_hours : undefined,
    start_time: q.start_time || undefined,
    end_time: q.end_time || undefined,
    application_id: Number.isFinite(appId) && q.application_id !== '' ? appId : undefined,
    session_id: q.session_id || undefined,
    ip: q.ip || undefined,
    status_code:
      q.status_code !== '' && q.status_code !== null && Number.isFinite(statusCode)
        ? statusCode
        : undefined,
    method: q.method || undefined,
    path: q.path || undefined,
    result: q.result || undefined,
  }
}

/** 时间范围是否有效：recent_hours（1–720），或完整的起止时间 */
function hasTimeRange(q: AccessLogQueryState): boolean {
  if (typeof q.recent_hours === 'number' && q.recent_hours >= 1) return true
  return Boolean(q.start_time && q.end_time)
}

export interface AccessLogPageState {
  query: AccessLogQueryState
  rows: Ref<AccessLog[]>
  total: Ref<number>
  loading: Ref<boolean>
  error: Ref<string | null>
  page: Ref<number>
  pageSize: Ref<number>
  load: () => Promise<void>
  search: () => Promise<void>
  reset: () => Promise<void>
  loadMore: () => Promise<void>
  refresh: () => Promise<void>
  finished: Ref<boolean>
  refreshing: Ref<boolean>
  /** 时间范围没选完整：视图就地提示，并且不发起请求 */
  timeInvalid: Ref<boolean>
  /** PC 端自定义时间范围的日期区间（value-format YYYY-MM-DD HH:mm:ss） */
  dateRange: Ref<[string, string] | null>
  /** 手机端时间范围行的文字 */
  timeRangeText: Ref<string>
  /** 时间范围底部动作面板的开合（手机） */
  rangeOpen: Ref<boolean>
  /** 自定义时间范围弹层（手机） */
  customOpen: Ref<boolean>
  presetOptions: ComputedRef<{value: string; label: string}[]>
  applyPreset: (value: string) => void
  /** 动作面板选中项（手机）：从 action 对象里取预设值 */
  pickRange: (action: unknown) => void
  applyCustomRange: (start: string, end: string) => void
  appOptions: Ref<{value: number; label: string}[]>
  methodOptions: {value: string; label: string}[]
  resultOptions: ComputedRef<{value: AccessResult | ''; label: string}[]>
  /** 手机端的组合搜索框：纯数字按会话 / 3 位数字按状态码 / IP 形状按 IP，其余按路径前缀 */
  mobileKw: Ref<string>
  mobileSearch: () => Promise<void>
  /** 点会话标识：把会话筛选设为该会话并重新查询 */
  applySession: (sessionId: string | null) => void
  canExport: ComputedRef<boolean>
  exporting: Ref<boolean>
  doExport: () => Promise<void>
  statusTone: (code: number) => Tone
}

export function useAccessLog(): AccessLogPageState {
  const t = i18n.global.t
  const {can} = usePermission()

  // 先于 useListPage 声明：fetcher 闭包里会用到
  const timeInvalid = ref(false)

  const list = useListPage<AccessLog, AccessLogQueryState>({
    fetcher: (q) => {
      const state = q as AccessLogQueryState & PageQuery
      if (!hasTimeRange(state)) {
        // 时间范围是接口的硬性要求：没选完整就不发请求
        timeInvalid.value = true
        return Promise.resolve({list: [], total: 0})
      }
      timeInvalid.value = false
      return logApi.accessLogs({...buildQuery(state), page: q.page, page_size: q.page_size})
    },
    defaults: DEFAULTS,
    sync: true,
  })

  const dateRange = ref<[string, string] | null>(null)
  const rangeOpen = ref(false)
  const customOpen = ref(false)
  const mobileKw = ref('')
  const exporting = ref(false)
  const appOptions = ref<{value: number; label: string}[]>([])

  const presetOptions = computed(() => [
    {value: 'h1', label: t('monitor.accessLog.preset1h')},
    {value: 'h24', label: t('monitor.accessLog.preset24h')},
    {value: 'd7', label: t('monitor.accessLog.preset7d')},
    {value: 'd30', label: t('monitor.accessLog.preset30d')},
    {value: 'custom', label: t('monitor.accessLog.presetCustom')},
  ])

  const methodOptions = ['GET', 'POST', 'PUT', 'DELETE', 'PATCH', 'HEAD', 'OPTIONS'].map((m) => ({
    value: m,
    label: m,
  }))

  const resultOptions = computed(() => [
    {value: '' as const, label: t('monitor.accessLog.resultAll')},
    ...dictOptions('accessResult'),
  ])

  const timeRangeText = computed(() => {
    const q = list.query
    if (q.preset !== 'custom' && typeof q.recent_hours === 'number') {
      const hit = presetOptions.value.find((item) => PRESET_HOURS[item.value] === q.recent_hours)
      return hit?.label ?? t('monitor.accessLog.timeLabel')
    }
    if (q.start_time && q.end_time) return `${q.start_time} ~ ${q.end_time}`
    return t('monitor.accessLog.timeLabel')
  })

  /** 预设项变了：recent_hours 与起止时间二选一，选了预设就清掉自定义时间并立即查询 */
  function applyPreset(value: string) {
    const q = list.query
    q.preset = value
    timeInvalid.value = false
    if (value === 'custom') {
      q.recent_hours = ''
      return
    }
    const hours = PRESET_HOURS[value]
    if (!hours) return
    q.recent_hours = hours
    q.start_time = ''
    q.end_time = ''
    dateRange.value = null
    void search()
  }

  function pickRange(action: unknown) {
    const preset = (action as {preset?: string} | null)?.preset ?? ''
    rangeOpen.value = false
    if (preset === 'custom') {
      customOpen.value = true
      return
    }
    if (preset) applyPreset(preset)
  }

  function applyCustomRange(start: string, end: string) {
    const q = list.query
    q.preset = 'custom'
    q.recent_hours = ''
    q.start_time = start
    q.end_time = end
    dateRange.value = [start, end]
    customOpen.value = false
    timeInvalid.value = false
    void search()
  }

  async function search() {
    const q = list.query
    if (q.preset === 'custom') {
      const range = dateRange.value
      if (!range || !range[0] || !range[1]) {
        timeInvalid.value = true
        return
      }
      q.start_time = range[0]
      q.end_time = range[1]
      q.recent_hours = ''
    }
    if (!hasTimeRange(q)) {
      timeInvalid.value = true
      return
    }
    timeInvalid.value = false
    await list.search()
  }

  async function reset() {
    Object.assign(list.query, DEFAULTS)
    dateRange.value = null
    mobileKw.value = ''
    timeInvalid.value = false
    await list.search()
  }

  /** 手机的组合搜索框：一个框覆盖会话 / IP / 状态码 / 路径前缀四类筛选（按输入形状区分） */
  async function mobileSearch() {
    const raw = mobileKw.value.trim()
    const q = list.query
    q.session_id = ''
    q.ip = ''
    q.path = ''
    q.status_code = ''
    if (/^\d{3}$/.test(raw)) {
      q.status_code = Number(raw)
    } else if (/^\d+$/.test(raw)) {
      q.session_id = raw
    } else if (/^(\d{1,3}\.){3}\d{1,3}$/.test(raw)) {
      q.ip = raw
    } else if (raw) {
      q.path = raw
    }
    await search()
  }

  function applySession(sessionId: string | null) {
    if (!sessionId) return
    list.query.session_id = String(sessionId)
    mobileKw.value = ''
    void search()
  }

  const canExport = computed(() => can('monitor:access-log:export'))

  /** 按当前筛选导出 Excel（后端上限 10 万行）。时间范围同样必填 */
  async function doExport() {
    const q = list.query
    if (exporting.value) return
    if (!hasTimeRange(q)) {
      timeInvalid.value = true
      return
    }
    exporting.value = true
    try {
      const {blob, filename} = await logApi.exportAccess(buildQuery(q))
      saveBlob(blob, filename ?? exportFilename('uamp-access-logs'))
      toast(t('monitor.accessLog.exportDone'))
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      exporting.value = false
    }
  }

  /** 状态码的颜色：2xx / 3xx 绿、4xx 橙、5xx 红 */
  function statusTone(code: number): Tone {
    if (code >= 500) return 'bad'
    if (code >= 400) return 'warn'
    return 'ok'
  }

  onMounted(() => {
    // 地址栏恢复的筛选值都是字符串：数字字段转回数值，下拉与数字输入框才能正确选中
    const q = list.query as AccessLogQueryState
    if (typeof q.application_id === 'string' && q.application_id !== '') {
      q.application_id = Number(q.application_id)
    }
    if (typeof q.status_code === 'string' && q.status_code !== '') {
      q.status_code = Number(q.status_code)
    }
    void appApi
      .listApps({page: 1, page_size: 100})
      .then((data) => {
        appOptions.value = data.list.map((app) => ({value: app.id, label: app.name}))
      })
      .catch(() => {
        // 应用下拉加载失败不阻塞列表：下拉里暂时只有"全部应用"
      })
    // 首次加载：默认带最近 7 天（recent_hours=168），直接查询
    void list.load()
  })

  return {
    query: list.query,
    rows: list.rows,
    total: list.total,
    loading: list.loading,
    error: list.error,
    page: list.page,
    pageSize: list.pageSize,
    load: list.load,
    search,
    reset,
    loadMore: list.loadMore,
    refresh: list.refresh,
    finished: list.finished,
    refreshing: list.refreshing,
    timeInvalid,
    dateRange,
    timeRangeText,
    rangeOpen,
    customOpen,
    presetOptions,
    applyPreset,
    pickRange,
    applyCustomRange,
    appOptions,
    methodOptions,
    resultOptions,
    mobileKw,
    mobileSearch,
    applySession,
    canExport,
    exporting,
    doExport,
    statusTone,
  }
}
