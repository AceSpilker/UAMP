// 门户会话：授权码名称、过期时间、来源 IP 等信息，以及按分组组织的应用菜单。
// 两样都只来自服务端：是否过期以接口的 401 为准，这里算出的剩余时间只用于显示。
import {computed, onScopeDispose, ref, watch} from 'vue'
import {defineStore} from 'pinia'
import {portalApi} from '@/api/portal'
import {errorText} from '@/i18n/errors'
import {forgetAuthCode} from '@/portal/utils/authCode'
import {beijingNow, now, parseTime} from '@/utils/time'
import type {PortalMenuGroup, PortalSession} from '@/types'

/** 剩余不足这个数时显示提醒条（5 分钟） */
export const EXPIRE_WARN_MS = 5 * 60_000
/** 剩余时间的刷新间隔：页面每 60 秒重新算一次 */
export const TICK_MS = 60_000

export const usePortalSessionStore = defineStore('portal-session', () => {
  const session = ref<PortalSession | null>(null)
  const groups = ref<PortalMenuGroup[]>([])
  const menuLoaded = ref(false)
  const menuLoading = ref(false)
  const menuError = ref<string | null>(null)
  /** "现在"的时刻：每 60 秒更新一次，剩余时间跟着重新计算（已按服务端时钟校准） */
  const tick = ref(now())
  let timer: number | undefined

  const isLoggedIn = computed(() => session.value !== null)
  const name = computed(() => session.value?.name ?? '')
  /** 头像里的首字母（中文名称取第一个字） */
  const initial = computed(() => Array.from(name.value.trim())[0]?.toUpperCase() ?? '')
  const apps = computed(() => groups.value.flatMap((g) => g.apps))
  const groupCount = computed(() => groups.value.length)
  /** 可访问的应用数：以会话信息里的数字为准，菜单还没加载时先用菜单里的个数 */
  const appCount = computed(() => session.value?.app_count ?? apps.value.length)
  const expiresAt = computed(() => parseTime(session.value?.expires_at))
  /** 剩余毫秒数；可能为负（按本机估算已到期，是否真的到期由接口决定） */
  const remainingMs = computed(() => {
    void tick.value // 依赖"现在"：定时器更新它时重新计算
    const expires = expiresAt.value
    return session.value && expires ? expires.diff(beijingNow()) : 0
  })
  const expiringSoon = computed(() => isLoggedIn.value && remainingMs.value < EXPIRE_WARN_MS)

  function bump() {
    tick.value = now()
  }

  function startClock() {
    if (timer === undefined) timer = window.setInterval(bump, TICK_MS)
  }

  function stopClock() {
    if (timer !== undefined) window.clearInterval(timer)
    timer = undefined
  }

  // 有会话才计时；会话清空后停掉定时器
  watch(isLoggedIn, (on) => (on ? startClock() : stopClock()), {immediate: true})
  onScopeDispose(stopClock)

  /** 登录成功或守卫确认会话有效后写入 */
  function setSession(data: PortalSession) {
    session.value = {...data}
    tick.value = now()
  }

  /** 续期成功：只更新过期时间与时长 */
  function setExpiresAt(expires_at: string, duration_minutes?: number) {
    if (!session.value) return
    session.value = {
      ...session.value,
      expires_at,
      duration_minutes: duration_minutes ?? session.value.duration_minutes,
    }
    tick.value = now()
  }

  /** 应用菜单只来自服务端；加载过一次就不再重复请求（force 为 true 时强制重新加载，用于失败后的重试） */
  async function loadMenu(force = false) {
    if (menuLoading.value || (menuLoaded.value && !force)) return
    menuLoading.value = true
    menuError.value = null
    try {
      const data = await portalApi.apps()
      groups.value = data.groups
      menuLoaded.value = true
    } catch (err) {
      menuError.value = errorText(err)
    } finally {
      menuLoading.value = false
    }
  }

  function clear() {
    session.value = null
    groups.value = []
    menuLoaded.value = false
    menuLoading.value = false
    menuError.value = null
    forgetAuthCode() // 会话没了，记住的授权码掩码数据也一并清掉
  }

  return {
    session,
    groups,
    apps,
    menuLoaded,
    menuLoading,
    menuError,
    isLoggedIn,
    name,
    initial,
    groupCount,
    appCount,
    expiresAt,
    remainingMs,
    expiringSoon,
    setSession,
    setExpiresAt,
    loadMenu,
    clear,
  }
})
