// 路由实例、语言初始化、页面标题、两组全局守卫（门户一组、后台一组，互不干扰）。
import {watch} from 'vue'
import {createRouter, createWebHistory} from 'vue-router'
import type {RouteLocationNormalized, RouteLocationRaw} from 'vue-router'
import {portalApi} from '@/api/portal'
import {isUnauthorizedError, onAdminUnauthorized} from '@/api/http'
import {useAdminAppStore} from '@/admin/stores/app'
import {useUserStore} from '@/admin/stores/user'
import {safeAdminRedirect} from '@/admin/utils/redirect'
import {DEFAULT_LOCALE, detectLocale, i18n, setLocale} from '@/i18n'
import {usePortalSessionStore} from '@/portal/stores/session'
import {isSpaPath, safeRedirect} from '@/portal/utils/redirect'
import {usePlatformStore} from '@/stores/platform'
import {ADMIN_FORBIDDEN, ADMIN_HOME, ADMIN_LOGIN, PORTAL_HOME, routes, VERIFY_PAGE} from './routes'

export const router = createRouter({
  // base 取自 vite.config.ts 的 base（/）
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  // 新打开的页面回到顶部；前进、后退时回到离开时的位置
  scrollBehavior: (_to, _from, saved) => saved ?? {top: 0},
})

let bootstrapped = false

/** 等平台接口的时间上限：超过就先按默认语言把页面显示出来，不等它 */
const BOOTSTRAP_TIMEOUT_MS = 2500

/** 用户有没有明确选过语言（地址栏 ?lang= 或上次的选择） */
function hasLocalePreference(): boolean {
  return (
    new URLSearchParams(location.search).has('lang') || localStorage.getItem('uamp_lang') !== null
  )
}

/**
 * 首次导航前定下界面语言：?lang= 优先，其次是上次的选择，最后才是平台参数里的默认语言。
 * 平台接口慢或不可用时不一直等：先按默认语言显示；结果回来之后，用户没有明确偏好的话再换成平台的默认语言。
 */
async function bootstrapLocale(): Promise<void> {
  const platform = usePlatformStore()
  const pending = platform.load()
  let timer: number | undefined
  const info = await Promise.race([
    pending.catch(() => null), // 接口不可用：按默认语言启动，页脚、品牌区会在渲染时再试一次
    new Promise<null>((resolve) => {
      timer = window.setTimeout(() => resolve(null), BOOTSTRAP_TIMEOUT_MS)
    }),
  ])
  if (timer !== undefined) window.clearTimeout(timer)
  // 只应用、不记忆：这次的选择不是用户做的
  setLocale(detectLocale(info?.default_locale ?? DEFAULT_LOCALE), {persist: false})
  if (info) return
  void pending
    .then((late) => {
      if (!hasLocalePreference()) setLocale(late.default_locale, {persist: false})
    })
    .catch(() => undefined)
}

/** 取地址栏里的 redirect 参数（只认字符串） */
function redirectParam(to: RouteLocationNormalized): string | null {
  const raw = to.query.redirect
  return typeof raw === 'string' && raw ? raw : null
}

/**
 * 门户守卫：以 GET /portal/session/ 的结果为准，不在前端根据时间自行判断，避免客户端时钟不准导致误判。
 * 已有有效会话时进验证页会直接进入 redirect 指定的站内地址（没有则进 /portal）；
 * 进 /portal 而没有有效会话时回到验证页，并带上 reason。
 */
async function portalGuard(to: RouteLocationNormalized): Promise<boolean | RouteLocationRaw> {
  const session = usePortalSessionStore()
  try {
    session.setSession(await portalApi.session({skipUnauthorized: true}))
  } catch (err) {
    session.clear()
    if (to.path === VERIFY_PAGE) return true
    return {
      path: VERIFY_PAGE,
      query: {...to.query, reason: isUnauthorizedError(err) ? 'expired' : 'failed'},
    }
  }
  if (to.path !== VERIFY_PAGE) return true
  const target = safeRedirect(redirectParam(to)) ?? PORTAL_HOME
  // redirect 又指回验证页：按没有 redirect 处理，否则会原地打转
  const next = target === VERIFY_PAGE ? PORTAL_HOME : target
  if (isSpaPath(next)) return next
  // 应用的地址（如 /data/list）不是前端路由：整页跳转过去
  window.location.replace(next)
  return false
}

/**
 * 后台守卫：先请求 GET /admin/auth/me/。未登录时跳到登录页并记录来源地址；
 * 已登录访问登录页时直接进入工作台；目标路由需要的权限点不在当前管理员的权限点集合中时进入 403 页。
 */
async function adminGuard(to: RouteLocationNormalized): Promise<boolean | RouteLocationRaw> {
  const user = useUserStore()
  if (!user.loaded) {
    try {
      await user.load()
    } catch {
      user.clear()
    }
  }
  if (to.meta.public) {
    if (!user.isLoggedIn) return true
    // 已登录访问登录页：进入来源地址（后台页面），没有则进入工作台
    return safeAdminRedirect(redirectParam(to)) ?? ADMIN_HOME
  }
  if (!user.isLoggedIn) {
    return {path: ADMIN_LOGIN, query: {redirect: to.fullPath}, replace: true}
  }
  if (to.meta.permission && !user.hasPermission(to.meta.permission)) {
    return {path: ADMIN_FORBIDDEN, replace: true}
  }
  return true
}

router.beforeEach(async (to) => {
  if (!bootstrapped) {
    bootstrapped = true // 先置位：首次导航只初始化一次语言
    await bootstrapLocale()
  }
  if (to.meta.area === 'portal') return portalGuard(to)
  if (to.meta.area === 'admin') return adminGuard(to)
  return true
})

/** 页面标题：语言包里的页面名 + 平台名称 */
function setTitle(to: RouteLocationNormalized): void {
  const key = to.meta.title
  const title = key && i18n.global.te(key) ? i18n.global.t(key) : ''
  const brand = usePlatformStore().displayName
  document.title = title && title !== brand ? `${title} - ${brand}` : brand
}

router.afterEach((to) => setTitle(to))
// 切换语言时页面标题跟着变
watch(i18n.global.locale, () => setTitle(router.currentRoute.value))

// 请求层发现后台会话过期时，用 router.replace 进登录页，不整页刷新；登录后回到来源地址
onAdminUnauthorized((redirect) => {
  useUserStore().clear()
  useAdminAppStore().stopPolling()
  void router.replace({path: ADMIN_LOGIN, query: {redirect}})
})
