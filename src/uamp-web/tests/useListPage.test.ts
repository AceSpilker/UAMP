// 列表页状态：翻页、搜索、重置、手机上的上拉加载
import {describe, expect, it} from 'vitest'
import {useListPage} from '@/composables/useListPage'

interface Row {
  id: number
}
type Query = {page: number; page_size: number; kw?: string}

/** 等在途的请求都落地（不经过路由的 useListPage 不需要路由环境） */
async function flush(times = 20): Promise<void> {
  for (let i = 0; i < times; i++) await Promise.resolve()
}

/** 造一个按页返回数据的 fetcher：总共 total 条，每页 page_size 条 */
function makeFetcher(total: number) {
  const calls: Query[] = []
  const fetcher = (query: Query) => {
    calls.push({...query})
    const start = (query.page - 1) * query.page_size
    const count = Math.max(0, Math.min(query.page_size, total - start))
    const list = Array.from({length: count}, (_, i) => ({id: start + i + 1}))
    return Promise.resolve({list, total})
  }
  return {calls, fetcher}
}

describe('useListPage', () => {
  it('load 取当前页', async () => {
    const {calls, fetcher} = makeFetcher(45)
    const list = useListPage<Row, {kw: string}>({fetcher, defaults: {kw: ''}, pageSize: 10})
    await list.load()
    expect(list.rows.value).toHaveLength(10)
    expect(list.total.value).toBe(45)
    expect(calls[0]).toMatchObject({page: 1, page_size: 10})
    expect(list.finished.value).toBe(false)
  })

  it('PC 上直接写页码就会重新请求', async () => {
    const {calls, fetcher} = makeFetcher(45)
    const list = useListPage<Row, {kw: string}>({fetcher, defaults: {kw: ''}, pageSize: 10})
    await list.load()
    list.page.value = 2
    await flush()
    expect(calls).toHaveLength(2)
    expect(calls[1]).toMatchObject({page: 2})
    expect(list.rows.value[0]?.id).toBe(11)
    expect(list.page.value).toBe(2)
    list.page.value = 2 // 页码没变：不重复请求
    await flush()
    expect(calls).toHaveLength(2)
  })

  it('search 回到第一页；reset 恢复默认筛选条件', async () => {
    const {calls, fetcher} = makeFetcher(45)
    const list = useListPage<Row, {kw: string}>({fetcher, defaults: {kw: ''}, pageSize: 10})
    list.page.value = 3
    await flush()
    list.query.kw = 'abc'
    await list.search()
    expect(calls.at(-1)).toMatchObject({page: 1, kw: 'abc'})
    await list.reset()
    expect(list.query.kw).toBe('')
    expect(calls.at(-1)).toMatchObject({page: 1, kw: ''})
  })

  it('当前页已经没有数据（最后一页被删光）时退到最后一页', async () => {
    const {calls, fetcher} = makeFetcher(10)
    const list = useListPage<Row, Record<string, never>>({fetcher, defaults: {}, pageSize: 10})
    list.page.value = 3
    await flush()
    expect(list.page.value).toBe(1)
    expect(list.rows.value).toHaveLength(10)
    expect(calls.at(-1)).toMatchObject({page: 1})
  })

  it('请求失败：error 有文案、rows 清空；之后能重新加载', async () => {
    let fail = true
    const list = useListPage<Row, Record<string, never>>({
      fetcher: () =>
        fail ? Promise.reject(new Error('网络异常')) : Promise.resolve({list: [{id: 1}], total: 1}),
      defaults: {},
    })
    await list.load()
    expect(list.error.value).toBe('网络异常')
    expect(list.rows.value).toEqual([])
    expect(list.total.value).toBe(0)
    expect(list.loading.value).toBe(false)
    fail = false
    await list.load()
    expect(list.error.value).toBeNull()
    expect(list.rows.value).toEqual([{id: 1}])
  })

  it('手机：上拉加载追加下一页，加载完后 finished', async () => {
    const {fetcher} = makeFetcher(25)
    const list = useListPage<Row, Record<string, never>>({fetcher, defaults: {}, pageSize: 10})
    await list.load()
    await list.loadMore()
    expect(list.rows.value).toHaveLength(20)
    expect(list.page.value).toBe(2)
    await list.loadMore()
    expect(list.rows.value).toHaveLength(25)
    expect(list.finished.value).toBe(true)
    const before = list.rows.value.length
    await list.loadMore() // 已经是最后一页：不再请求
    expect(list.rows.value).toHaveLength(before)
    expect(list.loading.value).toBe(false)
  })
})
