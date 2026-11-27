// Nginx 服务状态页的全部逻辑：状态详情（monitorApi.nginx）、30 秒自动刷新（仅页面可见时）、错误日志尾部。
import {computed, onScopeDispose, onMounted, ref, watch, type ComputedRef, type Ref} from 'vue'
import {nginxApi} from '@/api/admin/nginx'
import {monitorApi} from '@/api/admin/monitor'
import {errorText} from '@/i18n/errors'
import {LOG_LINES_OPTIONS} from '@/components/pc/LogViewer/LogViewer'
import {usePermission} from '@/composables/usePermission'
import type {ErrorLog, NginxStatus} from '@/types'

/** 状态自动刷新间隔（毫秒） */
const AUTO_REFRESH_MS = 30_000

export type NginxRunState = 'running' | 'stopped' | 'unknown'

/** 进程表里的一行：master 一行、worker 汇总一行 */
export interface NginxProcRow {
  key: string
  role: 'master' | 'worker'
  pid: number | null
  count: number
  startedAt: string | null
}

export interface NginxPageState {
  loading: Ref<boolean>
  refreshing: Ref<boolean>
  error: Ref<string | null>
  data: Ref<NginxStatus | null>
  hasData: Ref<boolean>
  /** Agent 不可达：运行信息显示"未知"，不沿用旧值 */
  runState: ComputedRef<NginxRunState>
  procRows: ComputedRef<NginxProcRow[]>
  canViewLog: ComputedRef<boolean>
  load: (force?: boolean) => Promise<void>
  refresh: () => Promise<void>
  // 错误日志尾部
  logLines: Ref<number>
  logLinesOptions: readonly number[]
  logData: Ref<ErrorLog | null>
  logLoading: Ref<boolean>
  logText: ComputedRef<string>
  loadLog: () => Promise<void>
}

export function useNginxStatus(): NginxPageState {
  const {can} = usePermission()

  const data = ref<NginxStatus | null>(null)
  const loading = ref(false)
  const refreshing = ref(false)
  const error = ref<string | null>(null)
  const loaded = ref(false)

  // 错误日志（只读）：行数选择、内容、截断标记；没有 nginx:log:view 权限时整段不请求也不显示
  const logLines = ref<number>(LOG_LINES_OPTIONS[1] ?? 200)
  const logData = ref<ErrorLog | null>(null)
  const logLoading = ref(false)
  const canViewLog = computed(() => can('nginx:log:view'))

  async function load() {
    if (loading.value) return
    loading.value = true
    error.value = null
    try {
      data.value = await monitorApi.nginx()
      loaded.value = true
    } catch (err) {
      error.value = errorText(err)
    } finally {
      loading.value = false
    }
  }

  async function refresh() {
    try {
      await load()
    } finally {
      refreshing.value = false
    }
  }

  async function loadLog() {
    if (!canViewLog.value || logLoading.value) return
    logLoading.value = true
    try {
      logData.value = await nginxApi.errorLog(logLines.value)
    } catch {
      // 日志失败不打断页面：日志区保持空态，全局请求层已提示过网络类错误
    } finally {
      logLoading.value = false
    }
  }

  // 行数变了立即重新取一次；刷新按钮走 loadLog
  watch(logLines, () => {
    void loadLog()
  })

  // 页面可见期间每 30 秒自动刷新一次状态（切到后台不请求；日志只手动刷新）
  let timer: number | undefined
  function startAutoRefresh() {
    if (timer !== undefined) return
    timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void load()
    }, AUTO_REFRESH_MS)
  }
  function stopAutoRefresh() {
    if (timer !== undefined) window.clearInterval(timer)
    timer = undefined
  }
  onMounted(() => {
    void load()
    if (canViewLog.value) void loadLog()
    startAutoRefresh()
  })
  onScopeDispose(stopAutoRefresh)

  const runState = computed<NginxRunState>(() => {
    const status = data.value
    if (!status || !status.reachable) return 'unknown'
    return status.running ? 'running' : 'stopped'
  })

  const procRows = computed<NginxProcRow[]>(() => {
    const status = data.value
    if (!status || !status.reachable) return []
    const rows: NginxProcRow[] = []
    if (status.master_pid !== null) {
      rows.push({
        key: 'master',
        role: 'master',
        pid: status.master_pid,
        count: 1,
        startedAt: status.started_at,
      })
    }
    if (status.workers !== null) {
      rows.push({key: 'worker', role: 'worker', pid: null, count: status.workers, startedAt: null})
    }
    return rows
  })

  const logText = computed(() => (logData.value?.lines ?? []).join('\n'))

  return {
    loading,
    refreshing,
    error,
    data,
    hasData: loaded,
    runState,
    procRows,
    canViewLog,
    load,
    refresh,
    logLines,
    logLinesOptions: LOG_LINES_OPTIONS,
    logData,
    logLoading,
    logText,
    loadLog,
  }
}
