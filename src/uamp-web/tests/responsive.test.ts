// 选端判断：窗口跨过 768 时视图互换（用 mock 的 matchMedia 模拟窗口宽度变化）
import {beforeEach, describe, expect, it, vi} from 'vitest'

type Listener = () => void

// useResponsive 在模块加载时就调用 matchMedia：mock 必须在它被导入之前装好，所以放在 vi.hoisted 里，
// 再用动态 import 取这个模块
const media = vi.hoisted(() => {
  /** 造一个 matchMedia：按"窗口宽度"回答各条媒体查询是否命中，并记下 change 事件的监听 */
  const queries = new Map<string, {matches: boolean; listeners: Set<() => void>}>()
  const state = {width: 1440}
  const limitOf = (query: string) => /max-width:\s*([\d.]+)px/.exec(query)
  const matchMedia = vi.fn((query: string) => {
    const entry = queries.get(query) ?? {matches: false, listeners: new Set<Listener>()}
    queries.set(query, entry)
    const max = limitOf(query)
    entry.matches = max !== null && state.width <= Number(max[1])
    return {
      get matches() {
        return entry.matches
      },
      media: query,
      onchange: null,
      addEventListener: (_: string, cb: Listener) => {
        entry.listeners.add(cb)
      },
      removeEventListener: (_: string, cb: Listener) => {
        entry.listeners.delete(cb)
      },
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }
  })
  vi.stubGlobal('matchMedia', matchMedia)
  return {
    /** 改变窗口宽度；跨过断点的查询会通知它的监听（浏览器就是这样触发 change 的） */
    resize(next: number) {
      state.width = next
      for (const [query, entry] of queries) {
        const max = limitOf(query)
        const now = max !== null && state.width <= Number(max[1])
        if (now === entry.matches) continue
        entry.matches = now
        for (const cb of entry.listeners) cb()
      }
    },
  }
})

const {isMobile, MOBILE_MAX, TABLET_MAX, useResponsive} =
  await import('@/composables/useResponsive')

describe('useResponsive', () => {
  beforeEach(() => {
    media.resize(1440)
  })

  it('桌面：不是手机，也不是紧凑形态', () => {
    const {viewport, isMobile: mobile, isTablet, isCompact} = useResponsive()
    expect(mobile.value).toBe(false)
    expect(viewport.value).toBe('desktop')
    expect(isTablet.value).toBe(false)
    expect(isCompact.value).toBe(false)
  })

  it('窗口拉到 768–959：平板，仍是 PC 布局的紧凑形态', () => {
    const {viewport, isMobile: mobile, isTablet, isCompact} = useResponsive()
    media.resize(820)
    expect(viewport.value).toBe('tablet')
    expect(mobile.value).toBe(false)
    expect(isTablet.value).toBe(true)
    expect(isCompact.value).toBe(true)
  })

  it('窗口拉到 767.5 以下：换成手机视图', () => {
    const {viewport, isMobile: mobile, isCompact} = useResponsive()
    media.resize(767.5)
    expect(viewport.value).toBe('mobile')
    expect(mobile.value).toBe(true)
    expect(isCompact.value).toBe(true)
    expect(isMobile.value).toBe(true) // 导出的全局 isMobile 与 useResponsive() 里的是同一个
  })

  it('再拉回桌面：视图换回来', () => {
    const {viewport, isMobile: mobile} = useResponsive()
    media.resize(390)
    media.resize(1024)
    expect(viewport.value).toBe('desktop')
    expect(mobile.value).toBe(false)
  })

  it('断点数值与设计一致：手机 < 768，平板到 959', () => {
    expect(MOBILE_MAX).toBe(767.98)
    expect(TABLET_MAX).toBe(959.98)
    expect(globalThis.matchMedia).toHaveBeenCalledTimes(2) // 全应用只有两个监听
  })
})
