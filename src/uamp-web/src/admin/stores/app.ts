// 后台的全局状态：Nginx 运行状态、工作台概览、待发布变更数与通知。
// 数据来自 GET /manage/dashboard/overview/ 与 GET /manage/nginx/status/，在外壳挂载期间每 60 秒轮询一次。
import {computed, onScopeDispose, ref, watch} from 'vue'
import {defineStore} from 'pinia'
import {configApi} from '@/api/admin/config'
import {nginxApi} from '@/api/admin/nginx'
import {errorText} from '@/i18n/errors'
import type {AlertLevel, Dashboard, NginxStatus} from '@/types'
import {useUserStore} from './user'

/** 轮询间隔（毫秒） */
export const POLL_INTERVAL_MS = 60_000

/** 通知铃铛里的一条提醒：key 是语言包键，params 是占位符，to 是点击后去的页面 */
export interface AdminNotice {
  id: string
  level: AlertLevel
  key: string
  params?: Record<string, unknown>
  to?: string
}

export const useAdminAppStore = defineStore('admin-app', () => {
  const user = useUserStore()

  const overview = ref<Dashboard | null>(null)
  const nginx = ref<NginxStatus | null>(null)
  const loading = ref(false)
  const error = ref<string | null>(null)
  const lastLoadedAt = ref<number | null>(null)
  let timer: number | undefined

  /** 能看 Nginx 状态的才去请求它（接口权限点 nginx:config:view） */
  const canViewNginx = computed(() => user.hasPermission('nginx:config:view'))
  const pendingChanges = computed(
    () => nginx.value?.pending_changes ?? overview.value?.nginx.pending_changes ?? 0,
  )
  const drifted = computed(() => nginx.value?.drifted ?? overview.value?.nginx.drifted ?? false)
  const reachable = computed(
    () => nginx.value?.reachable ?? overview.value?.nginx.reachable ?? true,
  )
  const unhealthyCount = computed(
    () => overview.value?.apps.unhealthy ?? overview.value?.unhealthy_apps.length ?? 0,
  )
  const expiringCount = computed(() => overview.value?.auth_codes.expiring_7d ?? 0)

  /** 入口只链到当前管理员能进的页面：没有权限时不带链接，只做提示 */
  function link(perms: [string, string][]): string | undefined {
    const hit = perms.find(([perm]) => user.hasPermission(perm))
    return hit?.[1]
  }

  /** 通知铃铛的提醒：待发布变更、配置漂移、Agent 不可达、异常应用、7 天内过期的授权码 */
  const notices = computed<AdminNotice[]>(() => {
    const list: AdminNotice[] = []
    if (pendingChanges.value > 0) {
      list.push({
        id: 'pending',
        level: 'warning',
        key: 'component.notice.pending',
        params: {n: pendingChanges.value},
        to: link([
          ['nginx:config:view', '/admin/proxy/nginx'],
          ['monitor:nginx:view', '/admin/monitor/nginx'],
        ]),
      })
    }
    if (!reachable.value) {
      list.push({
        id: 'unreachable',
        level: 'error',
        key: 'component.notice.unreachable',
        to: link([
          ['nginx:config:view', '/admin/proxy/nginx'],
          ['monitor:nginx:view', '/admin/monitor/nginx'],
        ]),
      })
    }
    if (drifted.value) {
      list.push({
        id: 'drift',
        level: 'warning',
        key: 'component.notice.drift',
        to: link([
          ['nginx:config:view', '/admin/proxy/nginx'],
          ['monitor:nginx:view', '/admin/monitor/nginx'],
        ]),
      })
    }
    if (unhealthyCount.value > 0) {
      list.push({
        id: 'unhealthy',
        level: 'error',
        key: 'component.notice.unhealthy',
        params: {n: unhealthyCount.value},
        to: link([
          ['monitor:health:view', '/admin/monitor/health'],
          ['app:application:list', '/admin/app/list'],
        ]),
      })
    }
    if (expiringCount.value > 0) {
      list.push({
        id: 'expiring',
        level: 'warning',
        key: 'component.notice.expiring',
        params: {n: expiringCount.value},
        to: link([['auth:code:list', '/admin/auth/code']]),
      })
    }
    return list
  })

  /** 刷新一次：概览总是取；Nginx 状态只在有权限时取。两个请求各自成败，互不影响 */
  async function refresh() {
    if (loading.value) return
    loading.value = true
    error.value = null
    const tasks: Promise<unknown>[] = [
      configApi.dashboardOverview().then((data) => {
        overview.value = data
      }),
    ]
    if (canViewNginx.value) {
      tasks.push(
        nginxApi.status().then((data) => {
          nginx.value = data
        }),
      )
    }
    try {
      const results = await Promise.allSettled(tasks)
      const failed = results.find((r) => r.status === 'rejected')
      if (failed && failed.status === 'rejected') error.value = errorText(failed.reason)
      lastLoadedAt.value = Date.now()
    } finally {
      loading.value = false
    }
  }

  function onVisible() {
    // 切回标签页时立即刷一次，不用等下一个周期
    if (document.visibilityState === 'visible') void refresh()
  }

  /** 开始轮询：后台外壳挂载时调用。页面在后台时不请求 */
  function startPolling() {
    if (timer !== undefined) return
    void refresh()
    timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void refresh()
    }, POLL_INTERVAL_MS)
    document.addEventListener('visibilitychange', onVisible)
  }

  function stopPolling() {
    if (timer !== undefined) window.clearInterval(timer)
    timer = undefined
    document.removeEventListener('visibilitychange', onVisible)
  }

  // 权限在操作途中被收回、退出登录：停止轮询并清空
  watch(
    () => user.isLoggedIn,
    (on) => {
      if (!on) {
        stopPolling()
        overview.value = null
        nginx.value = null
      }
    },
  )
  onScopeDispose(stopPolling)

  return {
    overview,
    nginx,
    loading,
    error,
    lastLoadedAt,
    canViewNginx,
    pendingChanges,
    drifted,
    reachable,
    unhealthyCount,
    expiringCount,
    notices,
    refresh,
    startPolling,
    stopPolling,
  }
})
