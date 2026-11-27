// 操作日志页的全部逻辑：分页列表（时间范围可选，不填 = 后端默认最近 30 天）、筛选、详情（含脱敏请求参数与追踪号）。
import {computed, onMounted, ref, type ComputedRef, type Ref} from 'vue'
import {logApi} from '@/api/admin/log'
import {errorText} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {useListPage} from '@/composables/useListPage'
import {dictOptions} from '@/utils/dict'
import {copyText} from '@/utils/clipboard'
import {beijingNow, TIME_FORMAT} from '@/utils/time'
import {toast} from '@/ui/feedback'
import type {OperationLog, OperationLogDetail, OperationResult} from '@/types'

/** 时间范围快捷项：value → 小时数；不传时间 = 后端默认最近 30 天 */
const PRESET_HOURS: Record<string, number> = {h1: 1, h24: 24, d7: 168, d30: 720}

export interface OpLogQueryState {
  preset: string
  start_time: string
  end_time: string
  module: string
  action: string
  result: OperationResult | ''
  keyword: string
}

const DEFAULTS: OpLogQueryState = {
  preset: '',
  start_time: '',
  end_time: '',
  module: '',
  action: '',
  result: '',
  keyword: '',
}

/** 操作日志里会出现的模块（后端 log_module 的取值）；文案见 system.operationLog.module.* */
const MODULE_KEYS = ['app', 'auth', 'proxy', 'nginx', 'system', 'audit', 'monitor'] as const

export interface OperationLogPageState {
  query: OpLogQueryState
  rows: Ref<OperationLog[]>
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
  dateRange: Ref<[string, string] | null>
  timeRangeText: Ref<string>
  /** 时间范围底部动作面板的开合（手机） */
  rangeOpen: Ref<boolean>
  presetOptions: ComputedRef<{value: string; label: string}[]>
  applyPreset: (value: string) => void
  pickRange: (action: unknown) => void
  applyCustomRange: (start: string, end: string) => void
  moduleOptions: ComputedRef<{value: string; label: string}[]>
  resultOptions: ComputedRef<{value: OperationResult | ''; label: string}[]>
  moduleLabel: (module: string) => string
  adminText: (row: OperationLog) => string
  targetText: (row: OperationLog) => string
  // 详情
  detailOpen: Ref<boolean>
  detailLoading: Ref<boolean>
  detail: Ref<OperationLogDetail | null>
  openDetail: (row: OperationLog) => Promise<void>
  copyTrace: () => Promise<void>
}

export function useOperationLog(): OperationLogPageState {
  const t = i18n.global.t

  const list = useListPage<OperationLog, OpLogQueryState>({
    fetcher: (q) => {
      const state = q as OpLogQueryState
      // 快捷预设：请求时按"北京时间现在"换算成起止时间；不填时间 = 后端默认最近 30 天
      let range: {start_time?: string; end_time?: string} = {}
      if (state.start_time && state.end_time) {
        range = {start_time: state.start_time, end_time: state.end_time}
      } else {
        const hours = PRESET_HOURS[state.preset]
        if (hours) {
          const end = beijingNow()
          const start = end.subtract(hours, 'hour')
          range = {start_time: start.format(TIME_FORMAT), end_time: end.format(TIME_FORMAT)}
        }
      }
      return logApi.operationLogs({
        ...range,
        module: state.module || undefined,
        action: state.action || undefined,
        result: state.result || undefined,
        keyword: state.keyword || undefined,
        page: q.page,
        page_size: q.page_size,
      })
    },
    defaults: DEFAULTS,
    sync: true,
  })

  const dateRange = ref<[string, string] | null>(null)
  const rangeOpen = ref(false)

  const presetOptions = computed(() => [
    {value: '', label: t('system.operationLog.presetDefault')},
    {value: 'h1', label: t('system.operationLog.preset1h')},
    {value: 'h24', label: t('system.operationLog.preset24h')},
    {value: 'd7', label: t('system.operationLog.preset7d')},
    {value: 'd30', label: t('system.operationLog.preset30d')},
    {value: 'custom', label: t('system.operationLog.presetCustom')},
  ])

  const timeRangeText = computed(() => {
    const q = list.query
    if (q.start_time && q.end_time) return `${q.start_time} ~ ${q.end_time}`
    const hit = presetOptions.value.find((item) => item.value === q.preset)
    return hit?.label ?? t('system.operationLog.timeLabel')
  })

  function applyPreset(value: string) {
    const q = list.query
    q.preset = value
    if (value === 'custom') {
      q.start_time = ''
      q.end_time = ''
      return
    }
    q.start_time = ''
    q.end_time = ''
    dateRange.value = null
    void search()
  }

  function pickRange(action: unknown) {
    const preset = (action as {preset?: string} | null)?.preset ?? ''
    rangeOpen.value = false
    if (preset === 'custom') {
      // 手机端：进入自定义范围，由视图弹出滚轮选择
      qPresetCustom()
      return
    }
    if (preset || preset === '') applyPreset(preset)
  }

  function qPresetCustom() {
    list.query.preset = 'custom'
    list.query.start_time = ''
    list.query.end_time = ''
  }

  function applyCustomRange(start: string, end: string) {
    const q = list.query
    q.preset = 'custom'
    q.start_time = start
    q.end_time = end
    dateRange.value = [start, end]
    void search()
  }

  async function search() {
    const q = list.query
    if (q.preset === 'custom') {
      const range = dateRange.value
      if (range && range[0] && range[1]) {
        q.start_time = range[0]
        q.end_time = range[1]
      } else {
        // 自定义但还没选完整：按"默认最近 30 天"处理
        q.preset = ''
        q.start_time = ''
        q.end_time = ''
      }
    }
    await list.search()
  }

  async function reset() {
    Object.assign(list.query, DEFAULTS)
    dateRange.value = null
    await list.search()
  }

  const moduleOptions = computed(() => [
    {value: '', label: t('system.operationLog.moduleAll')},
    ...MODULE_KEYS.map((key) => ({value: key, label: moduleLabel(key)})),
  ])

  const resultOptions = computed(() => [
    {value: '' as const, label: t('system.operationLog.resultAll')},
    ...dictOptions('result'),
  ])

  /** 模块文案：语言包里没有的取值原样显示（业务数据兜底） */
  function moduleLabel(module: string): string {
    const key = `system.operationLog.module.${module}`
    return i18n.global.te(key) ? t(key) : module
  }

  /** 定时任务触发的操作没有管理员：显示"系统" */
  const adminText = (row: OperationLog) => row.username || t('system.operationLog.systemAdmin')

  const targetText = (row: OperationLog) => {
    if (!row.target_type && !row.target_id) return '—'
    if (!row.target_id) return row.target_type
    return `${row.target_type} ${row.target_id}`
  }

  // ---------------- 详情 ----------------

  const detailOpen = ref(false)
  const detailLoading = ref(false)
  const detail = ref<OperationLogDetail | null>(null)

  async function openDetail(row: OperationLog) {
    detailOpen.value = true
    detailLoading.value = true
    detail.value = null
    try {
      detail.value = await logApi.operationLogDetail(row.id)
    } catch (err) {
      toast(errorText(err), 'error')
      detailOpen.value = false
    } finally {
      detailLoading.value = false
    }
  }

  async function copyTrace() {
    const trace = detail.value?.trace_id
    if (!trace) return
    const okFlag = await copyText(trace)
    toast(okFlag ? t('common.copied') : t('common.copyFailed'), okFlag ? 'success' : 'error')
  }

  onMounted(() => {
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
    dateRange,
    timeRangeText,
    rangeOpen,
    presetOptions,
    applyPreset,
    pickRange,
    applyCustomRange,
    moduleOptions,
    resultOptions,
    moduleLabel,
    adminText,
    targetText,
    detailOpen,
    detailLoading,
    detail,
    openDetail,
    copyTrace,
  }
}
