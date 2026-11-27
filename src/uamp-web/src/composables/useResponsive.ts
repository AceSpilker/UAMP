import {computed, reactive, readonly} from 'vue'

/** 与 styles/_breakpoints.scss 保持一致 */
export const MOBILE_MAX = 767.98
export const TABLET_MAX = 959.98

export type Viewport = 'mobile' | 'tablet' | 'desktop'

const mobileQuery = window.matchMedia(`(max-width: ${MOBILE_MAX}px)`)
const tabletQuery = window.matchMedia(`(max-width: ${TABLET_MAX}px)`)

function current(): Viewport {
  return mobileQuery.matches ? 'mobile' : tabletQuery.matches ? 'tablet' : 'desktop'
}

const state = reactive({viewport: current()})
const sync = () => {
  state.viewport = current()
}
mobileQuery.addEventListener('change', sync) // 全应用只有这两个监听，不管组件里有没有调用 useResponsive() 都会更新
tabletQuery.addEventListener('change', sync)

/** 是不是手机：决定用哪套组件库、哪一份视图。不限于组件内使用，请求层、工具函数里也能用 */
export const isMobile = computed(() => state.viewport === 'mobile')

/** 当前端：mobile / tablet / desktop，窗口宽度变化时自动更新，全应用共用同一份状态 */
export function useResponsive() {
  return {
    viewport: computed(() => readonly(state).viewport),
    isMobile,
    isTablet: computed(() => state.viewport === 'tablet'),
    isCompact: computed(() => state.viewport !== 'desktop'), // 平板与小窗口：PC 布局的紧凑形态
  }
}
