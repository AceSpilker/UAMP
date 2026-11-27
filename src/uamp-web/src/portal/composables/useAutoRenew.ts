// 自动续期心跳。页面在前台、且最近 5 分钟内有鼠标、键盘、滚动或点击操作时，每 60 秒调用一次续期接口；
// 切到后台或长时间没有操作后停止。会话是否真的过期以接口为准：这里的本地估算只用来决定何时去续期。
import {getCurrentScope, onMounted, onScopeDispose} from 'vue'
import {portalApi} from '@/api/portal'
import {now} from '@/utils/time'
import {usePortalSessionStore} from '../stores/session'

/** 心跳间隔 */
const RENEW_INTERVAL_MS = 60_000
/** 多久没有操作算作"长时间没有操作" */
const ACTIVE_WINDOW_MS = 5 * 60_000
const ACTIVITY_EVENTS = [
  'mousemove',
  'keydown',
  'wheel',
  'scroll',
  'click',
  'touchstart',
  'pointerdown',
] as const

/** 等待中的续期请求：同一时刻只发一个 */
let renewing: Promise<void> | null = null

export function useAutoRenew() {
  const store = usePortalSessionStore()
  let lastActiveAt = now()
  let timer: number | undefined

  function isActiveRecently(): boolean {
    return now() - lastActiveAt < ACTIVE_WINDOW_MS
  }

  /** 续期一次。失败不提示：401 由请求层统一处理（回验证页），其它错误下一个周期再试 */
  async function renew(): Promise<void> {
    if (renewing) return renewing
    renewing = (async () => {
      try {
        const data = await portalApi.renew()
        store.setExpiresAt(data.expires_at, data.duration_minutes)
      } catch {
        // 网络抖动时保持原来的过期时间，等下一个周期
      } finally {
        renewing = null
      }
    })()
    return renewing
  }

  function heartbeat() {
    if (document.visibilityState !== 'visible' || !store.isLoggedIn) return
    if (!isActiveRecently()) return // 长时间没有操作：不再续期
    void renew()
  }

  function onActivity() {
    lastActiveAt = now()
    // 按本机估算已经到期（比如刚切回标签页）：立刻续期一次，由接口决定会话是否还有效
    if (store.isLoggedIn && store.remainingMs <= 0) void renew()
  }

  function onVisibilityChange() {
    // 切回标签页时立即续期一次，不用等下一个周期；长时间没操作的话等用户先动一下
    if (document.visibilityState === 'visible') heartbeat()
  }

  if (getCurrentScope()) {
    onMounted(() => {
      for (const event of ACTIVITY_EVENTS)
        window.addEventListener(event, onActivity, {passive: true})
      document.addEventListener('visibilitychange', onVisibilityChange)
      timer = window.setInterval(heartbeat, RENEW_INTERVAL_MS)
    })
    onScopeDispose(() => {
      for (const event of ACTIVITY_EVENTS) window.removeEventListener(event, onActivity)
      document.removeEventListener('visibilitychange', onVisibilityChange)
      if (timer !== undefined) window.clearInterval(timer)
      timer = undefined
    })
  }

  return {renew}
}
