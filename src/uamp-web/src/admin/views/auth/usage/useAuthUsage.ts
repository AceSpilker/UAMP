// 授权使用记录页的全部逻辑：只读列表（时间范围必填，默认最近 24 小时）、筛选（结果 / 失败原因 /
// 授权码 / 来源 IP / 关键字）、分页与导出 CSV。时间范围被清空时给出提示并且不发请求。
import {computed, onMounted, ref} from 'vue'
import type {ComputedRef, Ref, WritableComputedRef} from 'vue'
import {authCodeApi} from '@/api/admin/authCode'
import {useListPage} from '@/composables/useListPage'
import {usePermission} from '@/composables/usePermission'
import {i18n} from '@/i18n'
import {errorText, errorTextOf} from '@/i18n/errors'
import {toast} from '@/ui/feedback'
import {exportFilename, saveBlob} from '@/utils/download'
import {beijingNow, TIME_FORMAT} from '@/utils/time'
import type {AuthUsage, AuthUsageQuery, AuthUsageResult, PageQuery} from '@/types'

/** 检索条件（值都是字符串，地址栏恢复后类型不变；数字条件在请求前转换） */
export interface UsageQuery {
  start_time: string
  end_time: string
  result: string
  reason: string
  code_id: string
  ip: string
  keyword: string
}

/** 失败原因下拉的候选：验证判定顺序里会出现的使用记录错误码 */
const REASON_CODES = [20001, 20002, 20003, 20004, 20005, 20006, 20007, 20008, 20009, 20010]

export interface AuthUsagePageState {
  query: UsageQuery
  rows: Ref<AuthUsage[]>
  total: Ref<number>
  loading: Ref<boolean>
  refreshing: Ref<boolean>
  finished: Ref<boolean>
  error: Ref<string | null>
  page: WritableComputedRef<number>
  pageSize: WritableComputedRef<number>
  /** 时间范围没选（必填条件）：页面给出提示且不发请求 */
  rangeMissing: Ref<boolean>
  rangeOk: ComputedRef<boolean>
  /** 时间范围字段显示的文字（手机上的时间范围一栏） */
  rangeText: ComputedRef<string>
  resultOptions: ComputedRef<{label: string; value: string}[]>
  reasonOptions: ComputedRef<{label: string; value: string}[]>
  codeOptions: Ref<{label: string; value: string}[]>
  quickRanges: ComputedRef<{label: string; hours: number}[]>
  setQuickRange: (hours: number) => void
  reload: () => Promise<void>
  search: () => Promise<void>
  reset: () => Promise<void>
  loadMore: () => Promise<void>
  refresh: () => Promise<void>
  /** 失败原因文案（来自 errors 命名空间） */
  reasonText: (reason: number | null) => string
  canExport: ComputedRef<boolean>
  exporting: Ref<boolean>
  exportCsv: () => Promise<void>
}

export function useAuthUsage(): AuthUsagePageState {
  const {can} = usePermission()
  const t = i18n.global.t

  // 默认带出最近 24 小时（北京时间字符串，按东八区的"现在"计算）
  const defaultEnd = beijingNow().format(TIME_FORMAT)
  const defaultStart = beijingNow().subtract(24, 'hour').format(TIME_FORMAT)

  const rangeMissing = ref(false)

  const list = useListPage<AuthUsage, UsageQuery>({
    fetcher: async (q) => {
      // 时间范围是必填的筛选条件：没选就不发请求
      if (!q.start_time || !q.end_time) {
        rangeMissing.value = true
        return {list: [], total: 0}
      }
      rangeMissing.value = false
      const data = await authCodeApi.listUsage(toApiQuery(q))
      return {list: data.list, total: data.total}
    },
    defaults: {
      start_time: defaultStart,
      end_time: defaultEnd,
      result: '',
      reason: '',
      code_id: '',
      ip: '',
      keyword: '',
    },
    sync: true,
  })

  /** 字符串条件 → 接口的查询参数 */
  function toApiQuery(q: UsageQuery & PageQuery): AuthUsageQuery & PageQuery {
    return {
      start_time: q.start_time,
      end_time: q.end_time,
      result: (q.result || '') as AuthUsageResult | '',
      reason: q.reason === '' ? '' : Number(q.reason),
      code_id: q.code_id === '' ? '' : Number(q.code_id),
      ip: q.ip,
      keyword: q.keyword,
      page: q.page,
      page_size: q.page_size,
    }
  }

  const rangeOk = computed(() => !!(list.query.start_time && list.query.end_time))

  const rangeText = computed(() => {
    if (!rangeOk.value) return t('auth.usage.rangeRequired')
    return `${list.query.start_time} ~ ${list.query.end_time}`
  })

  const resultOptions = computed(() =>
    (['success', 'failed'] as AuthUsageResult[]).map((v) => ({
      label: t(`common.status.result.${v}`),
      value: v,
    })),
  )

  const reasonOptions = computed(() =>
    REASON_CODES.map((code) => ({label: errorTextOf(code), value: String(code)})),
  )

  const codeOptions = ref<{label: string; value: string}[]>([])

  async function loadCodeOptions() {
    try {
      const data = await authCodeApi.list({page: 1, page_size: 100})
      codeOptions.value = data.list.map((c) => ({
        label: c.code_hint ? `${c.name} · ${c.code_hint}` : c.name,
        value: String(c.id),
      }))
    } catch {
      // 下拉选项取不到就不展示这一项筛选
      codeOptions.value = []
    }
  }

  const quickRanges = computed(() => [
    {label: t('auth.usage.quick.h1'), hours: 1},
    {label: t('auth.usage.quick.h24'), hours: 24},
    {label: t('auth.usage.quick.d7'), hours: 24 * 7},
    {label: t('auth.usage.quick.d30'), hours: 24 * 30},
  ])

  /** 快捷时间范围：从现在往前数 hours 小时（北京时间字符串） */
  function setQuickRange(hours: number) {
    list.query.end_time = beijingNow().format(TIME_FORMAT)
    list.query.start_time = beijingNow().subtract(hours, 'hour').format(TIME_FORMAT)
    rangeMissing.value = false
    void list.search()
  }

  function reasonText(reason: number | null): string {
    return reason === null || reason === undefined ? '' : errorTextOf(reason)
  }

  const canExport = computed(() => can('auth:usage:export'))
  const exporting = ref(false)

  async function exportCsv() {
    if (!rangeOk.value) {
      void toast(t('auth.usage.rangeRequired'), 'info')
      return
    }
    exporting.value = true
    try {
      const result = await authCodeApi.exportUsage(
        toApiQuery({...list.query, page: 1, page_size: 1}),
      )
      saveBlob(result.blob, result.filename ?? exportFilename('uamp-auth-usage'))
      void toast(t('common.success'))
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      exporting.value = false
    }
  }

  onMounted(() => {
    void list.load()
    void loadCodeOptions()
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
    rangeMissing,
    rangeOk,
    rangeText,
    resultOptions,
    reasonOptions,
    codeOptions,
    quickRanges,
    setQuickRange,
    reload: list.load,
    search: list.search,
    reset: list.reset,
    loadMore: list.loadMore,
    refresh: list.refresh,
    reasonText,
    canExport,
    exporting,
    exportCsv,
  }
}
