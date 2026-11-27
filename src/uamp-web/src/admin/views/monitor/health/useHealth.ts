// 应用健康检查页的全部逻辑：健康汇总（不分页）、筛选与统计、立即检查 / 全部重新检查、检查记录弹层。
// 由 index.vue 持有，窗口跨过断点、两份视图互换时筛选条件与弹层状态不丢。
import {computed, onMounted, ref, type ComputedRef, type Ref} from 'vue'
import {useRoute} from 'vue-router'
import {appApi} from '@/api/admin/app'
import {monitorApi} from '@/api/admin/monitor'
import {errorText} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {dictLabel, dictValues} from '@/utils/dict'
import {confirm, toast} from '@/ui/feedback'
import {usePermission} from '@/composables/usePermission'
import type {AppHealth, AppsHealth, HealthRecord, HealthStatus} from '@/types'

/** 检查记录每页条数（弹层内自己的分页，与列表页的每页 20 条无关） */
const RECORDS_PAGE_SIZE = 10
/** 全部重新检查时同时进行的检查数：接口是同步探测，并发太多会压到目标服务 */
const CHECK_CONCURRENCY = 3
/** 响应耗时进度条的满刻度（毫秒）：比最慢的应用再慢的按 3 秒封顶 */
const LATENCY_SCALE = 3000

export interface HealthSummaryCard {
  key: string
  label: string
  value: number
  tone: string
}

export interface HealthPageState {
  loading: Ref<boolean>
  /** 手机下拉刷新中（绑到 van-pull-refresh 的 v-model） */
  refreshing: Ref<boolean>
  error: Ref<string | null>
  data: Ref<AppsHealth | null>
  hasData: ComputedRef<boolean>
  /** 全量数据已过期（通常是 worker 未运行） */
  stale: ComputedRef<boolean>
  generatedAt: ComputedRef<string>
  kw: Ref<string>
  statusFilter: Ref<HealthStatus | ''>
  statusOptions: ComputedRef<{value: HealthStatus | ''; label: string}[]>
  /** 按关键字与状态过滤后的行（顺序保持接口给定的"异常在前"） */
  rows: ComputedRef<AppHealth[]>
  /** 统计卡随筛选变化 */
  summary: ComputedRef<HealthSummaryCard[]>
  /** 过滤后最慢的耗时，进度条以它与 3 秒中较大者为满刻度 */
  maxLatency: ComputedRef<number>
  canCheck: ComputedRef<boolean>
  /** 正在"立即检查"的应用 id */
  checkingIds: Ref<Set<number>>
  recheckRunning: Ref<boolean>
  recheckDone: Ref<number>
  recheckTotal: Ref<number>
  recheckLabel: ComputedRef<string>
  load: (force?: boolean) => Promise<void>
  refresh: () => Promise<void>
  checkOne: (app: AppHealth) => Promise<void>
  checkAll: () => Promise<void>
  latencyPercent: (ms: number | null) => number
  latencyColor: (ms: number | null) => string
  // 检查记录弹层
  recordsOpen: Ref<boolean>
  recordsApp: Ref<AppHealth | null>
  recordsStatus: Ref<HealthStatus | ''>
  recordsStatusOptions: ComputedRef<{value: HealthStatus | ''; label: string}[]>
  recordsRows: Ref<HealthRecord[]>
  recordsTotal: Ref<number>
  recordsPage: Ref<number>
  recordsPageSize: number
  recordsLoading: Ref<boolean>
  recordsFinished: Ref<boolean>
  openRecords: (app: AppHealth) => void
  setRecordsStatus: (value: HealthStatus | '') => void
  setRecordsPage: (page: number) => Promise<void>
  loadMoreRecords: () => Promise<void>
}

const RECORD_STATUS_VALUES: (HealthStatus | '')[] = ['', 'healthy', 'unhealthy']

export function useHealth(): HealthPageState {
  const route = useRoute()
  const {can} = usePermission()
  const t = i18n.global.t

  const data = ref<AppsHealth | null>(null)
  const loading = ref(false)
  const refreshing = ref(false)
  const error = ref<string | null>(null)
  const loaded = ref(false)

  const kw = ref('')
  const statusFilter = ref<HealthStatus | ''>('')

  const checkingIds = ref<Set<number>>(new Set())
  const recheckRunning = ref(false)
  const recheckDone = ref(0)
  const recheckTotal = ref(0)

  const statusOptions = computed(() => [
    {value: '' as const, label: t('monitor.health.statusAll')},
    ...dictValues('health').map((value) => ({value, label: dictLabel('health', value)})),
  ])

  async function load(force = false) {
    if (loading.value) return
    loading.value = true
    error.value = null
    try {
      data.value = await monitorApi.appsHealth(force)
      loaded.value = true
    } catch (err) {
      error.value = errorText(err)
    } finally {
      loading.value = false
    }
  }

  /** 手机下拉刷新：force 跳过 10 秒汇总缓存，拉到的是最新结果 */
  async function refresh() {
    try {
      await load(true)
    } finally {
      refreshing.value = false
    }
  }

  const rows = computed<AppHealth[]>(() => {
    const all = (data.value?.apps ?? []) as AppHealth[]
    const word = kw.value.trim().toLowerCase()
    return all.filter((app) => {
      if (statusFilter.value && app.status !== statusFilter.value) return false
      if (
        word &&
        !app.name.toLowerCase().includes(word) &&
        !app.app_code.toLowerCase().includes(word)
      ) {
        return false
      }
      return true
    })
  })

  const summary = computed<HealthSummaryCard[]>(() => {
    const list = rows.value
    const countOf = (status: HealthStatus) => list.filter((app) => app.status === status).length
    return [
      {key: 'total', label: t('monitor.health.summaryTotal'), value: list.length, tone: 'indigo'},
      {
        key: 'healthy',
        label: dictLabel('health', 'healthy'),
        value: countOf('healthy'),
        tone: 'green',
      },
      {
        key: 'unhealthy',
        label: dictLabel('health', 'unhealthy'),
        value: countOf('unhealthy'),
        tone: 'rose',
      },
      {
        key: 'unknown',
        label: dictLabel('health', 'unknown'),
        value: countOf('unknown'),
        tone: 'slate',
      },
      {
        key: 'checking',
        label: dictLabel('health', 'checking'),
        value: countOf('checking'),
        tone: 'cyan',
      },
    ]
  })

  const maxLatency = computed(() =>
    rows.value.reduce((max, app) => Math.max(max, app.last_latency_ms ?? 0), 0),
  )

  /** 进度条：耗时相对满刻度的百分比，上限 100 */
  function latencyPercent(ms: number | null): number {
    if (ms === null) return 0
    const scale = Math.max(LATENCY_SCALE, maxLatency.value)
    return Math.min(100, Math.max(2, Math.round((ms / scale) * 100)))
  }

  function latencyColor(ms: number | null): string {
    if (ms === null) return '#e5e7f0'
    if (ms < 300) return '#22c55e'
    if (ms < 1000) return '#f59e0b'
    return '#f43f5e'
  }

  /** 立即检查单个应用：同步探测（通常 1 秒内），完成后强制刷新汇总 */
  async function checkOne(app: AppHealth) {
    if (checkingIds.value.has(app.application_id)) return
    checkingIds.value = new Set([...checkingIds.value, app.application_id])
    try {
      await appApi.checkHealth(app.application_id)
      toast(t('monitor.health.checkDone'))
      await load(true)
    } catch (err) {
      toast(t('monitor.health.checkFailedWith', {reason: errorText(err)}), 'error')
    } finally {
      const next = new Set(checkingIds.value)
      next.delete(app.application_id)
      checkingIds.value = next
    }
  }

  /**
   * 全部重新检查：对每个应用各发一次立即检查，最多 3 个同时在途（工作队列），
   * 全部结束后强制刷新汇总。单个应用失败（如没有主规则）不影响其余应用。
   */
  async function checkAll() {
    if (recheckRunning.value) return
    const apps = data.value?.apps ?? []
    if (apps.length === 0) return
    const ok = await confirm({
      title: t('monitor.health.recheckTitle'),
      message: t('monitor.health.recheckConfirm', {n: apps.length}),
    })
    if (!ok) return
    recheckRunning.value = true
    recheckDone.value = 0
    recheckTotal.value = apps.length
    const queue = [...apps]
    const workers = Array.from({length: Math.min(CHECK_CONCURRENCY, queue.length)}, async () => {
      while (queue.length > 0) {
        const app = queue.shift()
        if (!app) return
        try {
          await appApi.checkHealth(app.application_id)
        } catch {
          // 单个应用失败不中断整批：结果以随后的汇总刷新为准
        }
        recheckDone.value += 1
      }
    })
    await Promise.all(workers)
    await load(true)
    recheckRunning.value = false
    toast(t('monitor.health.recheckDone'))
  }

  const recheckLabel = computed(() =>
    recheckRunning.value
      ? t('monitor.health.rechecking', {done: recheckDone.value, total: recheckTotal.value})
      : t('monitor.health.recheck'),
  )

  // ---------------- 检查记录弹层 ----------------

  const recordsOpen = ref(false)
  const recordsApp = ref<AppHealth | null>(null)
  const recordsStatus = ref<HealthStatus | ''>('')
  const recordsRows = ref<HealthRecord[]>([])
  const recordsTotal = ref(0)
  const recordsPage = ref(1)
  const recordsLoading = ref(false)
  const recordsFinished = ref(false)

  const recordsStatusOptions = computed(() =>
    RECORD_STATUS_VALUES.map((value) => ({
      value,
      label: value === '' ? t('common.all') : dictLabel('health', value),
    })),
  )

  async function loadRecords(page: number, append = false) {
    const app = recordsApp.value
    if (!app || recordsLoading.value) return
    recordsLoading.value = true
    try {
      const data = await monitorApi.healthRecords(app.application_id, {
        status: recordsStatus.value || undefined,
        page,
        page_size: RECORDS_PAGE_SIZE,
      })
      recordsRows.value = append ? [...recordsRows.value, ...data.list] : data.list
      recordsTotal.value = data.total
      recordsPage.value = page
      recordsFinished.value = recordsRows.value.length >= data.total
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      recordsLoading.value = false
    }
  }

  function openRecords(app: AppHealth) {
    recordsApp.value = app
    recordsStatus.value = ''
    recordsRows.value = []
    recordsTotal.value = 0
    recordsPage.value = 1
    recordsFinished.value = false
    recordsOpen.value = true
    void loadRecords(1)
  }

  function setRecordsStatus(value: HealthStatus | '') {
    if (value === recordsStatus.value) return
    recordsStatus.value = value
    void loadRecords(1)
  }

  function setRecordsPage(page: number) {
    return loadRecords(page)
  }

  function loadMoreRecords() {
    return loadRecords(recordsPage.value + 1, true)
  }

  onMounted(() => {
    // 工作台的快捷入口会带 ?status=unhealthy（只看异常）或 ?check=1（直接开始全部重新检查）
    const status = route.query.status
    if (typeof status === 'string' && dictValues('health').includes(status as HealthStatus)) {
      statusFilter.value = status as HealthStatus
    }
    void load().then(() => {
      if (route.query.check === '1' && can('monitor:health:check')) void checkAll()
    })
  })

  return {
    loading,
    refreshing,
    error,
    data,
    hasData: computed(() => loaded.value),
    stale: computed(() => data.value?.stale ?? false),
    generatedAt: computed(() => data.value?.generated_at ?? ''),
    kw,
    statusFilter,
    statusOptions,
    rows,
    summary,
    maxLatency,
    canCheck: computed(() => can('monitor:health:check')),
    checkingIds,
    recheckRunning,
    recheckDone,
    recheckTotal,
    recheckLabel,
    load,
    refresh,
    checkOne,
    checkAll,
    latencyPercent,
    latencyColor,
    recordsOpen,
    recordsApp,
    recordsStatus,
    recordsStatusOptions,
    recordsRows,
    recordsTotal,
    recordsPage,
    recordsPageSize: RECORDS_PAGE_SIZE,
    recordsLoading,
    recordsFinished,
    openRecords,
    setRecordsStatus,
    setRecordsPage,
    loadMoreRecords,
  }
}
