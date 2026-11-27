// 配置发布记录的全部逻辑：全部发布尝试的列表（状态 / 触发方式 / 时间范围 / 操作人筛选）、
// 详情（分步结果、校验输出、失败原因）、版本内容查看（含回滚来源版本）。不引用任何组件库。
import {computed, onMounted, ref, watch} from 'vue'
import type {ComputedRef, Ref, WritableComputedRef} from 'vue'
import {nginxApi} from '@/api/admin/nginx'
import {useListPage} from '@/composables/useListPage'
import {usePermission} from '@/composables/usePermission'
import type {ViewState} from '@/composables/useViewProps'
import {errorText} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {toast} from '@/ui/feedback'
import {TIME_FORMAT, beijingNow} from '@/utils/time'
import {dictLabel} from '@/utils/dict'
import type {HistoryDetail, HistoryItem, PublishStatus, TriggerType} from '@/types'

/** 手机端时间范围的快捷选项（小时数）；'' 表示不限 */
type RangeHours = '' | 24 | 168 | 720

export interface PublishQuery {
  status: PublishStatus | ''
  trigger_type: TriggerType | ''
  start_time: string
  end_time: string
  created_by: number | ''
}

export interface PublishPageState {
  // 列表
  query: PublishQuery
  rows: Ref<HistoryItem[]>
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
  // 筛选
  rangeDates: Ref<[string, string] | null>
  onRangeDates: () => void
  rangeHours: Ref<RangeHours>
  rangeHoursOptions: ComputedRef<{name: string; value: string}[]>
  pickRangeHours: (value: string) => void
  rangeLabel: ComputedRef<string>
  statusOptions: ComputedRef<{label: string; value: PublishStatus}[]>
  statusFilterOptions: ComputedRef<{label: string; value: PublishStatus | ''}[]>
  triggerOptions: ComputedRef<{label: string; value: TriggerType}[]>
  triggerFilterOptions: ComputedRef<{label: string; value: TriggerType | ''}[]>
  operator: WritableComputedRef<number | null>
  canView: ComputedRef<boolean>
  // 详情
  detailOpen: Ref<boolean>
  detailLoading: Ref<boolean>
  detailError: Ref<string | null>
  detail: Ref<HistoryDetail | null>
  openDetail: (row: HistoryItem) => Promise<void>
  retryDetail: () => Promise<void>
  // 版本内容查看（详情里的按钮，也用于回滚来源版本）
  contentOpen: Ref<boolean>
  contentLoading: Ref<boolean>
  contentTitle: ComputedRef<string>
  contentText: Ref<string>
  openContent: (id: number) => Promise<void>
  // 展示辅助
  formatMs: (ms: number | null | undefined) => string
  stepLabel: (step: string) => string
  statusLabel: (value: PublishStatus) => string
  triggerLabel: (value: TriggerType) => string
}

/** 视图组件收到的状态：useViewProps 解包后的形状（页面私有子组件的 props 用它） */
export type PublishPageView = ViewState<PublishPageState>

const RANGE_LABEL_KEY: Record<Exclude<RangeHours, ''>, string> = {
  24: 'proxy.publish.range24h',
  168: 'proxy.publish.range7d',
  720: 'proxy.publish.range30d',
}

export function usePublishPage(): PublishPageState {
  const t = i18n.global.t
  const {can} = usePermission()

  const list = useListPage<HistoryItem, PublishQuery>({
    fetcher: (query) => nginxApi.history(query),
    defaults: {status: '', trigger_type: '', start_time: '', end_time: '', created_by: ''},
    sync: true,
  })
  const {query, search} = list
  const canView = computed(() => can('nginx:config:view'))

  /* ---------- 时间范围：PC 用精确范围，手机用快捷选项 ---------- */
  const rangeDates = ref<[string, string] | null>(null)
  const rangeHours = ref<RangeHours>('')

  function applyHours(v: RangeHours) {
    if (v === '') {
      query.start_time = ''
      query.end_time = ''
      return
    }
    query.start_time = beijingNow().subtract(v, 'hour').format(TIME_FORMAT)
    query.end_time = beijingNow().format(TIME_FORMAT)
  }

  function onRangeDates() {
    rangeHours.value = ''
    if (rangeDates.value) {
      query.start_time = rangeDates.value[0] ?? ''
      query.end_time = rangeDates.value[1] ?? ''
    } else {
      query.start_time = ''
      query.end_time = ''
    }
    void search()
  }

  function pickRangeHours(value: string) {
    const v = (value === '' ? '' : Number(value)) as RangeHours
    rangeHours.value = v
    rangeDates.value = null
    applyHours(v)
    void search()
  }

  watch(
    () => [query.start_time, query.end_time] as const,
    () => {
      // 列表被外部重置（地址栏恢复等）时，让两端的范围控件保持一致
      if (!query.start_time && !query.end_time) {
        rangeDates.value = null
        rangeHours.value = ''
      }
    },
  )

  const rangeHoursOptions = computed(() => [
    {name: t('proxy.publish.rangeAny'), value: ''},
    {name: t('proxy.publish.range24h'), value: '24'},
    {name: t('proxy.publish.range7d'), value: '168'},
    {name: t('proxy.publish.range30d'), value: '720'},
  ])
  const rangeLabel = computed(() =>
    rangeHours.value === ''
      ? query.start_time || query.end_time
        ? `${query.start_time} ~ ${query.end_time}`
        : t('proxy.publish.rangeAny')
      : t(RANGE_LABEL_KEY[rangeHours.value]),
  )

  const statusOptions = computed(() =>
    (['success', 'failed', 'rolled_back'] as PublishStatus[]).map((v) => ({
      label: dictLabel('publish', v),
      value: v,
    })),
  )
  const statusFilterOptions = computed(() => [
    {label: t('proxy.publish.filterStatus'), value: '' as const},
    ...statusOptions.value,
  ])
  const triggerOptions = computed(() =>
    (['manual', 'rollback'] as TriggerType[]).map((v) => ({
      label: dictLabel('trigger', v),
      value: v,
    })),
  )
  const triggerFilterOptions = computed(() => [
    {label: t('proxy.publish.filterTrigger'), value: '' as const},
    ...triggerOptions.value,
  ])

  /** 操作人 ID：输入框的 null 与查询里的 '' 互转 */
  const operator = computed<number | null>({
    get: () => (query.created_by === '' ? null : query.created_by),
    set: (v) => {
      query.created_by = v ?? ''
    },
  })

  async function resetAll() {
    rangeDates.value = null
    rangeHours.value = ''
    await list.reset()
  }

  /* ---------- 详情 ---------- */
  const detailOpen = ref(false)
  const detailLoading = ref(false)
  const detailError = ref<string | null>(null)
  const detail = ref<HistoryDetail | null>(null)
  const detailId = ref<number | null>(null)

  async function loadDetail(id: number) {
    detail.value = null
    detailError.value = null
    detailOpen.value = true
    detailLoading.value = true
    detailId.value = id
    try {
      detail.value = await nginxApi.historyDetail(id)
    } catch (err) {
      detailError.value = errorText(err)
    } finally {
      detailLoading.value = false
    }
  }

  function openDetail(row: HistoryItem) {
    return loadDetail(row.id)
  }

  function retryDetail() {
    return detailId.value !== null ? loadDetail(detailId.value) : Promise.resolve()
  }

  /* ---------- 版本内容查看：详情内复用，也用于回滚来源版本 ---------- */
  const contentOpen = ref(false)
  const contentLoading = ref(false)
  const contentText = ref('')
  const contentVersion = ref<number | null>(null)
  const contentTitle = computed(() =>
    contentVersion.value !== null
      ? t('proxy.publish.contentTitle', {version: contentVersion.value})
      : '',
  )
  const contentCache = new Map<number, string>()

  async function openContent(id: number) {
    contentOpen.value = true
    contentLoading.value = true
    try {
      if (!contentCache.has(id)) {
        const data = await nginxApi.historyDetail(id)
        contentCache.set(id, data.content)
        contentVersion.value = data.version_no
      }
      contentText.value = contentCache.get(id) ?? ''
    } catch (err) {
      contentText.value = ''
      contentVersion.value = null
      void toast(errorText(err), 'error')
    } finally {
      contentLoading.value = false
    }
  }

  /* ---------- 展示辅助 ---------- */
  function formatMs(ms: number | null | undefined): string {
    if (ms === null || ms === undefined) return ''
    return ms < 1000 ? t('proxy.publish.durationMs', {n: ms}) : `${(ms / 1000).toFixed(1)} s`
  }

  function stepLabel(step: string): string {
    return t(`proxy.publish.step.${step}`)
  }
  const statusLabel = (value: PublishStatus) => dictLabel('publish', value)
  const triggerLabel = (value: TriggerType) => dictLabel('trigger', value)

  onMounted(() => {
    // 从地址栏恢复的时间范围同步到 PC 的范围选择器
    if (query.start_time && query.end_time) {
      rangeDates.value = [query.start_time, query.end_time]
    }
  })

  return {
    query,
    rows: list.rows,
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
    rangeDates,
    onRangeDates,
    rangeHours,
    rangeHoursOptions,
    pickRangeHours,
    rangeLabel,
    statusOptions,
    statusFilterOptions,
    triggerOptions,
    triggerFilterOptions,
    operator,
    canView,
    detailOpen,
    detailLoading,
    detailError,
    detail,
    openDetail,
    retryDetail,
    contentOpen,
    contentLoading,
    contentTitle,
    contentText,
    openContent,
    formatMs,
    stepLabel,
    statusLabel,
    triggerLabel,
  }
}

/** 视图需要的实体类型随用随取（本文件只 re-export，不重复定义） */
export type {HistoryItem} from '@/types'
