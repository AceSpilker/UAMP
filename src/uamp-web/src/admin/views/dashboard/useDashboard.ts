// 工作台（平台概览）的全部逻辑：统计卡、Nginx 状态、授权码构成、快捷操作、应用运行状态。
// 数据来自后台全局状态（外壳挂载期间每 60 秒轮询一次工作台概览）；应用运行状态在有权限时另取健康检查汇总。
// 由 index.vue 持有，窗口跨过断点、两份视图互换时不丢。
import {computed, onMounted, ref, toRef, type ComputedRef, type Ref} from 'vue'
import {useRouter} from 'vue-router'
import {monitorApi} from '@/api/admin/monitor'
import {POLL_INTERVAL_MS, useAdminAppStore} from '@/admin/stores/app'
import {useUserStore} from '@/admin/stores/user'
import {i18n} from '@/i18n'
import {formatDateTime} from '@/composables/useLocaleFormat'
import type {AppHealth, HealthStatus} from '@/types'

/** 统计卡：点击进入对应的页面（没有权限时不带链接） */
export interface DashboardStat {
  key: string
  label: string
  value: number
  /** 数字下面的一行说明 */
  note: string
  /** 色相类名的后半段（tone--*） */
  tone: string
  to: string | null
  /** 只在手机上显示的统计块 */
  mobileOnly?: boolean
}

/** 快捷操作 */
export interface DashboardQuick {
  key: string
  label: string
  tone: string
  to: string | null
}

export interface DashboardKv {
  label: string
  value: string
}

export interface DashboardNginx {
  state: 'running' | 'stopped' | 'unknown'
  title: string
  rows: DashboardKv[]
  pending: number
  /** 待发布变更的处理入口（没有权限时为 null） */
  reviewTo: string | null
}

/** 授权码构成里的一个色段 */
export interface DashboardSegment {
  key: string
  label: string
  value: number
  color: string
}

export interface DashboardCodes {
  total: number
  segments: DashboardSegment[]
}

export interface DashboardPageState {
  loading: Ref<boolean>
  /** 手机下拉刷新中（绑到 van-pull-refresh 的 v-model） */
  refreshing: Ref<boolean>
  error: Ref<string | null>
  /** 已经取到过数据（之后的刷新不显示骨架屏） */
  hasData: ComputedRef<boolean>
  /** "数据每 60 秒刷新" */
  refreshNote: ComputedRef<string>
  stats: ComputedRef<DashboardStat[]>
  nginx: ComputedRef<DashboardNginx>
  codes: ComputedRef<DashboardCodes>
  quick: ComputedRef<DashboardQuick[]>
  /** 应用运行状态：只含启用中的应用，异常排在最前 */
  healthRows: ComputedRef<AppHealth[]>
  refresh: () => Promise<void>
  /** "查看全部"的入口：应用健康检查页（没有权限时为 null） */
  healthLink: ComputedRef<string | null>
  /** 进入某个页面 */
  go: (to: string | null) => void
}

const NGINX_TITLE: Record<DashboardNginx['state'], string> = {
  running: 'dashboard.nginx.running',
  stopped: 'dashboard.nginx.stopped',
  unknown: 'dashboard.nginx.unknown',
}

/** 状态的排序：异常在前 */
const STATUS_RANK: Record<HealthStatus, number> = {
  unhealthy: 0,
  checking: 1,
  unknown: 2,
  healthy: 3,
}

export function useDashboard(): DashboardPageState {
  const router = useRouter()
  const app = useAdminAppStore()
  const user = useUserStore()
  const t = i18n.global.t

  /** 全部启用应用的健康状态；没有权限或接口失败时为空，页面退回只显示概览里的异常应用 */
  const health = ref<AppHealth[] | null>(null)
  const refreshing = ref(false)

  /** 入口只链到当前管理员能进的页面 */
  function linkTo(perms: [string, string][]): string | null {
    const hit = perms.find(([perm]) => user.hasPermission(perm))
    return hit ? hit[1] : null
  }
  const appsLink = () => linkTo([['app:application:list', '/admin/app/list']])
  const healthLink = (query = '') =>
    linkTo([['monitor:health:view', `/admin/monitor/health${query}`]])
  const codesLink = () => linkTo([['auth:code:list', '/admin/auth/code']])
  const nginxLink = () =>
    linkTo([
      ['nginx:config:view', '/admin/proxy/nginx'],
      ['monitor:nginx:view', '/admin/monitor/nginx'],
    ])

  async function loadHealth() {
    if (!user.hasPermission('monitor:health:view')) return
    try {
      health.value = (await monitorApi.appsHealth()).apps
    } catch {
      // 概览里还有一份异常应用列表，这里失败不影响页面
    }
  }

  async function refresh() {
    try {
      await Promise.all([app.refresh(), loadHealth()])
    } finally {
      refreshing.value = false // van-pull-refresh 在触发 refresh 之前已经把它置为 true
    }
  }

  // 外壳挂载时已经开始轮询；直接打开这个页面时概览可能还没有，补取一次
  onMounted(() => {
    if (!app.overview) void app.refresh()
    void loadHealth()
  })

  const stats = computed<DashboardStat[]>(() => {
    const o = app.overview
    const apps = o?.apps
    const codes = o?.auth_codes
    return [
      {
        key: 'appsTotal',
        label: t('dashboard.stat.appsTotal'),
        value: apps?.total ?? 0,
        note: t('dashboard.stat.appsTotalNote', {n: apps?.active ?? 0}),
        tone: 'indigo',
        to: appsLink(),
      },
      {
        key: 'appsActive',
        label: t('dashboard.stat.appsActive'),
        value: apps?.active ?? 0,
        note: t('dashboard.stat.appsActiveNote', {
          n: Math.max(0, (apps?.total ?? 0) - (apps?.active ?? 0)),
        }),
        tone: 'cyan',
        to: appsLink(),
      },
      {
        key: 'appsUnhealthy',
        label: t('dashboard.stat.appsUnhealthy'),
        value: apps?.unhealthy ?? 0,
        note: t('dashboard.stat.appsUnhealthyNote'),
        tone: 'rose',
        to: healthLink('?status=unhealthy'),
      },
      {
        key: 'codesActive',
        label: t('dashboard.stat.codesActive'),
        value: codes?.active ?? 0,
        note: t('dashboard.stat.codesActiveNote', {n: codes?.total ?? 0}),
        tone: 'green',
        to: codesLink(),
      },
      {
        // PC 的第 5 张卡（原型图 11）；"待发布变更"只在手机的第六块出现
        key: 'codesExpiring',
        label: t('dashboard.stat.codesExpiring'),
        value: codes?.expiring_7d ?? 0,
        note: t('dashboard.stat.codesExpiringNote'),
        tone: 'amber',
        to: codesLink(),
      },
      {
        key: 'pending',
        label: t('dashboard.stat.pending'),
        value: app.pendingChanges,
        note: t('dashboard.stat.pendingNote'),
        tone: 'teal',
        to: nginxLink(),
        mobileOnly: true,
      },
    ]
  })

  const nginx = computed<DashboardNginx>(() => {
    const summary = app.overview?.nginx
    const detail = app.nginx
    const reachable = summary?.reachable ?? true
    const running = summary?.running ?? false
    const state: DashboardNginx['state'] = !reachable ? 'unknown' : running ? 'running' : 'stopped'
    const version = detail?.current_version ?? summary?.current_version ?? null
    return {
      state,
      title: t(NGINX_TITLE[state]),
      rows: [
        {
          label: t('dashboard.nginx.version'),
          value: detail?.version ?? t('dashboard.nginx.unknown'),
        },
        {
          label: t('dashboard.nginx.currentVersion'),
          value:
            version !== null ? t('common.version', {version}) : t('component.nginxCard.noVersion'),
        },
        {
          label: t('dashboard.nginx.lastPublish'),
          value: formatDateTime(detail?.published_at) || t('common.time.never'),
        },
        {label: t('dashboard.nginx.publishedBy'), value: detail?.published_by ?? ''},
      ],
      pending: app.pendingChanges,
      reviewTo: nginxLink(),
    }
  })

  // 授权码构成：图例按原型分 正常 / 7 天内过期 / 已过期 / 待启用 四类。
  // 概览接口只有 total / active / disabled / expiring_7d（没有单独的已过期、待启用计数），
  // 所以"待启用"取 disabled，"已过期"取其余额（已过期、已用尽、未开始等非正常状态）。
  const codes = computed<DashboardCodes>(() => {
    const c = app.overview?.auth_codes
    const total = c?.total ?? 0
    const active = c?.active ?? 0
    const expiring = c?.expiring_7d ?? 0
    const disabled = c?.disabled ?? 0
    return {
      total,
      segments: [
        {key: 'active', label: t('dashboard.codes.active'), value: active, color: '#5b6cff'},
        {key: 'expiring', label: t('dashboard.codes.expiring'), value: expiring, color: '#f59e0b'},
        {
          key: 'expired',
          label: t('dashboard.codes.expired'),
          value: Math.max(0, total - active - expiring - disabled),
          color: '#f43f5e',
        },
        {
          key: 'pendingEnable',
          label: t('dashboard.codes.pendingEnable'),
          value: disabled,
          color: '#94a3b8',
        },
      ],
    }
  })

  const quick = computed<DashboardQuick[]>(() => [
    {
      key: 'newApp',
      label: t('dashboard.quick.newApp'),
      tone: 'cyan',
      to: linkTo([['app:application:create', '/admin/app/list?create=1']]),
    },
    {
      key: 'genCode',
      label: t('dashboard.quick.genCode'),
      tone: 'violet',
      to: linkTo([['auth:code:create', '/admin/auth/code?create=1']]),
    },
    {
      key: 'publish',
      label: t('dashboard.quick.publish'),
      tone: 'amber',
      to: linkTo([['nginx:config:publish', '/admin/proxy/nginx']]),
    },
    {
      key: 'viewLog',
      label: t('dashboard.quick.viewLog'),
      tone: 'green',
      to: linkTo([['audit:operation-log:list', '/admin/system/operation-log']]),
    },
  ])

  const healthRows = computed<AppHealth[]>(() => {
    const rows = health.value ?? app.overview?.unhealthy_apps ?? []
    return [...rows].sort((a, b) => STATUS_RANK[a.status] - STATUS_RANK[b.status])
  })

  function go(to: string | null) {
    if (to) void router.push(to)
  }

  return {
    loading: toRef(app, 'loading'),
    refreshing,
    error: toRef(app, 'error'),
    hasData: computed(() => app.overview !== null),
    refreshNote: computed(() => t('dashboard.refreshNote', {n: POLL_INTERVAL_MS / 1000})),
    healthLink: computed(() => healthLink()),
    stats,
    nginx,
    codes,
    quick,
    healthRows,
    refresh,
    go,
  }
}
