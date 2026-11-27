// 全站列表页共用的状态：PC 的分页表格与手机的卡片列表都从这里取数据。
// 用法（页面自己的 use<Page>.ts 里）：
//   const list = useListPage<Application, AppListQuery>({
//     fetcher: (query) => appApi.listApps(query),
//     defaults: { keyword: '', group_id: '', is_active: '' },
//     sync: true,
//   })
//   return { ...list, openCreate, ... }
// Pc.vue 用 page / pageSize 接 el-pagination，翻页后自动重新请求；
// Mobile.vue 用 loadMore()（上拉加载，追加下一页）、refresh()（下拉刷新，从第一页补齐已加载的条数）。
import {computed, reactive, ref} from 'vue'
import type {Ref, WritableComputedRef} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import type {LocationQueryRaw, LocationQueryValue} from 'vue-router'
import {errorText} from '@/i18n/errors'
import type {PageQuery} from '@/types'
import {useResponsive} from './useResponsive'

/** 列表接口的返回：请求层解包后的 { list, total, page, page_size } 里用得到的两项 */
export interface ListResult<T> {
  list: T[]
  total: number
}

export interface ListPageOptions<T, Q extends object> {
  /** 取某一页数据：收到合并了页码与每页条数的查询条件 */
  fetcher: (query: Q & PageQuery) => Promise<ListResult<T>>
  /** 默认筛选条件。reset() 回到这里；有哪些筛选条件也以它的键为准 */
  defaults: Q
  /** 每页条数，默认 20（与后端默认一致；手机上每页也是 20 条） */
  pageSize?: number
  /**
   * 把筛选条件与页码同步到地址栏（router.replace），并在此后进入页面时恢复。
   * 窗口跨过断点时 PC 与手机两份视图互换、页面会重新挂载，开着它筛选条件与页码才不会丢。
   */
  sync?: boolean
}

export interface ListPageState<T, Q extends object> {
  /** 筛选条件（不含页码）。视图里用 v-model 直接改，改完调 search() */
  query: Q
  /** 当前数据：PC 上是当前页；手机上是已加载的各页累积 */
  rows: Ref<T[]>
  total: Ref<number>
  /** 正在请求 */
  loading: Ref<boolean>
  /** 最近一次失败的提示文案；成功或还没有请求过时为 null */
  error: Ref<string | null>
  /** 页码，从 1 开始。PC 上直接写（state.page = 2）就会重新请求 */
  page: WritableComputedRef<number>
  /** 每页条数。改了之后调 search() 回到第一页 */
  pageSize: WritableComputedRef<number>
  /** 按当前的筛选条件与页码重新请求，并替换 rows */
  load: () => Promise<void>
  /** 条件变了：回到第一页重新请求 */
  search: () => Promise<void>
  /** 恢复默认筛选条件并回到第一页 */
  reset: () => Promise<void>
  /** 手机上拉加载：追加下一页。加载完全部数据后 finished 为 true */
  loadMore: () => Promise<void>
  /** 手机下拉刷新：从第一页重新取，补齐已经加载的条数，列表不会跳回顶部 */
  refresh: () => Promise<void>
  /** 手机：已经是最后一页 */
  finished: Ref<boolean>
  /** 手机：正在下拉刷新（绑到 van-pull-refresh 的 v-model） */
  refreshing: Ref<boolean>
  /** 最近一次成功加载的时刻（毫秒时间戳），用于显示"更新于" */
  lastLoadedAt: Ref<number | null>
}

export const DEFAULT_PAGE_SIZE = 20
/** 手机上刷新时一次最多并行补取的页数：已经翻了很多页时，只补最近的几页 */
const MAX_BULK_PAGES = 5

function decodeValue(raw: LocationQueryValue | LocationQueryValue[], sample: unknown): unknown {
  if (Array.isArray(sample)) return (Array.isArray(raw) ? raw : [raw]).map(String)
  if (typeof sample === 'number') {
    const n = Number(Array.isArray(raw) ? raw[0] : raw)
    return Number.isFinite(n) ? n : sample
  }
  if (typeof sample === 'boolean') {
    const v = Array.isArray(raw) ? raw[0] : raw
    return v === '1' || v === 'true'
  }
  return String(Array.isArray(raw) ? raw[0] : raw)
}

function encodeValue(value: unknown): LocationQueryValue | LocationQueryValue[] | undefined {
  if (value === undefined || value === null || value === '') return undefined
  if (typeof value === 'boolean') return value ? '1' : '0'
  if (Array.isArray(value)) return value.length ? value.map(String) : undefined
  return String(value)
}

function sameQuery(a: LocationQueryRaw, b: Record<string, unknown>): boolean {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)])
  for (const key of keys) {
    const left = a[key]
    const right = b[key]
    const lv = Array.isArray(left) ? left.join(',') : left
    const rv = Array.isArray(right) ? right.join(',') : right
    if (lv !== rv) return false
  }
  return true
}

export function useListPage<T, Q extends object = Record<string, never>>(
  opts: ListPageOptions<T, Q>,
): ListPageState<T, Q> {
  const {isMobile} = useResponsive()
  const route = opts.sync ? useRoute() : undefined
  const router = opts.sync ? useRouter() : undefined

  const defaultSize = opts.pageSize ?? DEFAULT_PAGE_SIZE
  const defaults = {...opts.defaults} as Q
  const query = reactive({...defaults}) as Q
  const current = ref(1)
  const size = ref(defaultSize)
  const rows = ref([]) as Ref<T[]>
  const total = ref(0)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const refreshing = ref(false)
  const finished = ref(false)
  const lastLoadedAt = ref<number | null>(null)
  // 请求序号：快速翻页、连续搜索时，旧请求的响应晚到也不能覆盖新数据
  let requestSeq = 0
  // 是否有请求在途。不能用 loading 判断：van-list 触发 load 之前会先把 loading 置为 true
  let inflight = false

  const keys = Object.keys(defaults)

  /** 进入页面（或跨过断点重新挂载）时从地址栏恢复筛选条件与页码 */
  if (route) {
    const target = query as Record<string, unknown>
    for (const key of keys) {
      const raw = route.query[key]
      if (raw !== undefined)
        target[key] = decodeValue(raw, (defaults as Record<string, unknown>)[key])
    }
    const page = Number(route.query.page)
    if (Number.isInteger(page) && page > 0) current.value = page
    const pageSize = Number(route.query.page_size)
    if (Number.isInteger(pageSize) && pageSize > 0 && pageSize <= 100) size.value = pageSize
  }

  function fetchPage(page: number): Promise<ListResult<T>> {
    return opts.fetcher({...query, page, page_size: size.value})
  }

  function syncToRoute() {
    if (!route || !router) return
    const next: LocationQueryRaw = {}
    const source = query as Record<string, unknown>
    for (const key of keys) {
      const value = source[key]
      // 与默认值相同的条件不写进地址栏：地址栏里只留用户改过的
      if (value === (defaults as Record<string, unknown>)[key]) continue
      const encoded = encodeValue(value)
      if (encoded !== undefined) next[key] = encoded
    }
    if (current.value > 1) next.page = String(current.value)
    if (size.value !== defaultSize) next.page_size = String(size.value)
    // 其它查询参数（比如 ?lang=、?code=12）原样保留
    const merged: LocationQueryRaw = {...route.query}
    for (const key of [...keys, 'page', 'page_size']) {
      if (!(key in next)) merged[key] = undefined
    }
    Object.assign(merged, next)
    if (sameQuery(merged, route.query)) return
    void router.replace({query: merged}).catch(() => undefined)
  }

  /** 手机上从别的端切过来时页码可能大于 1：把第一页到当前页一次取齐，列表才对得上 */
  async function fetchUpToCurrent(): Promise<ListResult<T>> {
    if (current.value <= 1) return fetchPage(1)
    if (!isMobile.value) return fetchPage(current.value) // PC：只取当前页
    const pages = Math.min(current.value, MAX_BULK_PAGES)
    current.value = pages
    const results = await Promise.all(Array.from({length: pages}, (_, i) => fetchPage(i + 1)))
    return {list: results.flatMap((r) => r.list), total: results[pages - 1].total}
  }

  function apply(data: ListResult<T>) {
    total.value = data.total
    finished.value = rows.value.length >= data.total
    lastLoadedAt.value = Date.now()
  }

  async function load(): Promise<void> {
    const seq = ++requestSeq
    inflight = true
    loading.value = true
    error.value = null
    try {
      const data = await fetchUpToCurrent()
      if (seq !== requestSeq) return
      const last = Math.max(1, Math.ceil(data.total / size.value))
      if (data.list.length === 0 && data.total > 0 && current.value > last) {
        // 当前页已经没有数据（比如最后一页的记录被删光了）：退到最后一页重新加载
        current.value = last
        await load()
        return
      }
      rows.value = data.list
      apply(data)
      syncToRoute()
    } catch (err) {
      if (seq !== requestSeq) return
      error.value = errorText(err)
      rows.value = []
      total.value = 0
    } finally {
      if (seq === requestSeq) {
        loading.value = false
        inflight = false
      }
    }
  }

  async function loadMore(): Promise<void> {
    // van-list 在触发 load 之前已经把 loading 置为 true：不加载时要还原，否则列表卡住
    if (inflight || finished.value || error.value) {
      loading.value = false
      return
    }
    const seq = ++requestSeq
    inflight = true
    loading.value = true
    error.value = null
    const next = current.value + 1
    try {
      const data = await fetchPage(next)
      if (seq !== requestSeq) return
      rows.value = rows.value.concat(data.list)
      current.value = next
      apply(data)
      syncToRoute()
    } catch (err) {
      if (seq !== requestSeq) return
      error.value = errorText(err)
    } finally {
      if (seq === requestSeq) {
        loading.value = false
        inflight = false
      }
    }
  }

  async function refresh(): Promise<void> {
    // van-pull-refresh 在触发 refresh 之前已经把 refreshing 置为 true
    if (inflight) {
      refreshing.value = false
      return
    }
    if (!isMobile.value || current.value <= 1) {
      refreshing.value = false
      await load()
      return
    }
    const seq = ++requestSeq
    inflight = true
    error.value = null
    const pages = Math.min(current.value, MAX_BULK_PAGES)
    try {
      const results = await Promise.all(Array.from({length: pages}, (_, i) => fetchPage(i + 1)))
      if (seq !== requestSeq) return
      rows.value = results.flatMap((r) => r.list)
      current.value = pages
      apply({list: rows.value, total: results[pages - 1].total})
      syncToRoute()
    } catch (err) {
      if (seq !== requestSeq) return
      error.value = errorText(err)
    } finally {
      if (seq === requestSeq) {
        refreshing.value = false
        inflight = false
      }
    }
  }

  function toFirstPage(): Promise<void> {
    current.value = 1
    return load()
  }

  const page = computed<number>({
    get: () => current.value,
    // PC 上翻页：视图里写 state.page = 2，这里直接重新请求（不经过 search，避免请求两次）
    set: (value: number) => {
      if (value === current.value) return
      current.value = value
      void load()
    },
  })

  const pageSize = computed<number>({
    get: () => size.value,
    // 只改条数；回到第一页重新查询由随后调用的 search() 完成
    set: (value: number) => {
      size.value = value
    },
  })

  return {
    query,
    rows,
    total,
    loading,
    error,
    page,
    pageSize,
    load,
    search: toFirstPage,
    reset: () => {
      Object.assign(query, defaults)
      return toFirstPage()
    },
    loadMore,
    refresh,
    finished,
    refreshing,
    lastLoadedAt,
  }
}
