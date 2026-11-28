// 配置历史版本的全部逻辑：成功版本的列表、版本内容查看、任意两版本对比（内容逐行 + 规则级变更）、回滚。
// 回滚与发布共用同一套失败处理（publishErrors）。不引用任何组件库。
import {computed, onMounted, ref} from 'vue'
import type {ComputedRef, Ref, WritableComputedRef} from 'vue'
import {nginxApi} from '@/api/admin/nginx'
import {useListPage} from '@/composables/useListPage'
import {usePermission} from '@/composables/usePermission'
import {errorText} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {confirm, toast} from '@/ui/feedback'
import type {Change, HistoryDetail, HistoryItem, PublishStatus} from '@/types'
import {readPublishFailure, type PublishFailure} from '../nginx/publishErrors'

export interface HistoryVersionsQuery {
  status: PublishStatus | ''
}

export interface HistoryPageState {
  // 列表（只取发布成功的版本）
  query: HistoryVersionsQuery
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
  canView: ComputedRef<boolean>
  canRollback: ComputedRef<boolean>
  // 展示辅助
  sizeText: (bytes: number | null | undefined) => string
  versionLabel: (no: number) => string
  // 版本内容查看
  contentOpen: Ref<boolean>
  contentLoading: Ref<boolean>
  contentTitle: ComputedRef<string>
  contentText: Ref<string>
  openContent: (row: HistoryItem) => Promise<void>
  // 版本对比
  diffOpen: Ref<boolean>
  diffLoading: Ref<boolean>
  diffError: Ref<string | null>
  diffOldTitle: ComputedRef<string>
  diffNewTitle: ComputedRef<string>
  diffOldText: ComputedRef<string>
  diffNewText: ComputedRef<string>
  diffChanges: Ref<Change[]>
  againstId: Ref<number | null>
  againstOptions: ComputedRef<{label: string; value: number}[]>
  noOther: ComputedRef<boolean>
  openDiff: (row: HistoryItem) => Promise<void>
  setAgainst: (id: number) => Promise<void>
  // 回滚
  rollbackBusyId: Ref<number | null>
  askRollback: (row: HistoryItem) => Promise<void>
  failureOpen: Ref<boolean>
  failure: Ref<PublishFailure | null>
  closeFailure: () => void
}

export function useHistoryPage(): HistoryPageState {
  const t = i18n.global.t
  const {can} = usePermission()

  // 只列发布成功的版本（服务端过滤）
  const list = useListPage<HistoryItem, HistoryVersionsQuery>({
    fetcher: (query) => nginxApi.history({...query, status: 'success'}),
    defaults: {status: 'success'},
    sync: true,
  })
  const {rows, load} = list

  const canView = computed(() => can('nginx:config:view'))
  const canRollback = computed(() => can('nginx:config:rollback'))

  function sizeText(bytes: number | null | undefined): string {
    if (bytes === null || bytes === undefined) return '—'
    return bytes >= 1024
      ? t('proxy.history.sizeKb', {n: (bytes / 1024).toFixed(1)})
      : t('proxy.history.sizeB', {n: bytes})
  }

  function versionLabel(no: number): string {
    return t('common.version', {version: no})
  }

  /* ---------- 版本详情缓存：内容查看与对比共用 ---------- */
  const detailCache = new Map<number, HistoryDetail>()

  async function fetchDetail(id: number): Promise<HistoryDetail> {
    const hit = detailCache.get(id)
    if (hit) return hit
    const data = await nginxApi.historyDetail(id)
    detailCache.set(id, data)
    return data
  }

  /* ---------- 版本内容查看 ---------- */
  const contentOpen = ref(false)
  const contentLoading = ref(false)
  const contentText = ref('')
  const contentVersion = ref<number | null>(null)
  const contentTitle = computed(() =>
    contentVersion.value !== null
      ? `${t('proxy.history.contentTitle')} · ${versionLabel(contentVersion.value)}`
      : '',
  )

  async function openContent(row: HistoryItem) {
    contentVersion.value = row.version_no
    contentOpen.value = true
    if (detailCache.has(row.id)) {
      contentText.value = detailCache.get(row.id)!.content
      return
    }
    contentLoading.value = true
    try {
      const data = await fetchDetail(row.id)
      contentText.value = data.content
    } catch (err) {
      contentText.value = ''
      void toast(errorText(err), 'error')
    } finally {
      contentLoading.value = false
    }
  }

  /* ---------- 版本对比 ---------- */
  const diffOpen = ref(false)
  const diffLoading = ref(false)
  const diffError = ref<string | null>(null)
  const diffRow = ref<HistoryItem | null>(null)
  const diffRowDetail = ref<HistoryDetail | null>(null)
  const againstDetail = ref<HistoryDetail | null>(null)
  const diffChanges = ref<Change[]>([])
  const againstId = ref<number | null>(null)

  const diffOldTitle = computed(() =>
    diffRowDetail.value ? versionLabel(diffRowDetail.value.version_no) : '',
  )
  const diffNewTitle = computed(() =>
    againstDetail.value ? versionLabel(againstDetail.value.version_no) : '',
  )
  const diffOldText = computed(() => diffRowDetail.value?.content ?? '')
  const diffNewText = computed(() => againstDetail.value?.content ?? '')

  const againstOptions = computed(() =>
    rows.value
      .filter((r) => r.id !== diffRow.value?.id)
      .map((r) => ({label: versionLabel(r.version_no), value: r.id})),
  )
  const noOther = computed(() => rows.value.length < 2)

  /** 默认拿列表里紧挨着的一条作为对比对象 */
  function defaultAgainst(row: HistoryItem): number | null {
    const idx = rows.value.findIndex((r) => r.id === row.id)
    const next = rows.value[idx + 1] ?? rows.value.find((r) => r.id !== row.id)
    return next?.id ?? null
  }

  async function loadDiff(rowId: number, against: number) {
    diffLoading.value = true
    diffError.value = null
    try {
      const [oldDetail, newDetail, diff] = await Promise.all([
        fetchDetail(rowId),
        fetchDetail(against),
        nginxApi.historyDiff(rowId, against),
      ])
      diffRowDetail.value = oldDetail
      againstDetail.value = newDetail
      diffChanges.value = diff.changes
    } catch (err) {
      diffError.value = errorText(err)
    } finally {
      diffLoading.value = false
    }
  }

  async function openDiff(row: HistoryItem) {
    if (noOther.value) {
      void toast(t('proxy.history.noOther'), 'info')
      return
    }
    diffRow.value = row
    const against = defaultAgainst(row)
    againstId.value = against
    diffOpen.value = true
    if (against !== null) await loadDiff(row.id, against)
  }

  async function setAgainst(id: number) {
    const row = diffRow.value
    if (!row || id === againstId.value) return
    againstId.value = id
    await loadDiff(row.id, id)
  }

  /* ---------- 回滚：与发布同一套失败处理 ---------- */
  const rollbackBusyId = ref<number | null>(null)
  const failureOpen = ref(false)
  const failure = ref<PublishFailure | null>(null)

  function closeFailure() {
    failureOpen.value = false
    failure.value = null
  }

  async function askRollback(row: HistoryItem) {
    if (!canRollback.value || rollbackBusyId.value !== null) return
    const ok = await confirm({
      title: t('proxy.history.rollbackTitle'),
      message: t('proxy.history.rollbackConfirm', {
        version: versionLabel(row.version_no),
        time: row.published_at ?? row.created_at,
      }),
      confirmText: t('proxy.history.rollbackBtn'),
      danger: true,
    })
    if (!ok) return
    rollbackBusyId.value = row.id
    try {
      await nginxApi.rollback({version_id: row.id, confirmed: true})
      void toast(t('proxy.history.rollbackOk', {version: versionLabel(row.version_no)}))
      await load()
    } catch (err) {
      failure.value = readPublishFailure(err)
      failureOpen.value = true
    } finally {
      rollbackBusyId.value = null
    }
  }

  // 挂载即加载列表：其余列表页都有这一步，唯独本页漏了，导致进入页面永远是空列表
  onMounted(() => {
    void list.load()
  })

  return {
    query: list.query,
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
    reset: list.reset,
    loadMore: list.loadMore,
    refresh: list.refresh,
    canView,
    canRollback,
    sizeText,
    versionLabel,
    contentOpen,
    contentLoading,
    contentTitle,
    contentText,
    openContent,
    diffOpen,
    diffLoading,
    diffError,
    diffOldTitle,
    diffNewTitle,
    diffOldText,
    diffNewText,
    diffChanges,
    againstId,
    againstOptions,
    noOther,
    openDiff,
    setAgainst,
    rollbackBusyId,
    askRollback,
    failureOpen,
    failure,
    closeFailure,
  }
}

/** 视图需要的实体类型随用随取（本文件只 re-export，不重复定义） */
export type {Change, HistoryItem} from '@/types'
