// Nginx 配置管理的全部逻辑：状态卡（30 秒自动刷新）、配置预览与线上内容切换、变更清单、
// 发布流程（预览 → 校验 → 确认 → 发布）、校验、重载与错误日志。不引用任何组件库。
import {computed, onMounted, onScopeDispose, ref} from 'vue'
import type {ComputedRef, Ref} from 'vue'
import {useRouter} from 'vue-router'
import {nginxApi} from '@/api/admin/nginx'
import {formatRelative} from '@/composables/useLocaleFormat'
import {usePermission} from '@/composables/usePermission'
import type {ViewState} from '@/composables/useViewProps'
import {errorText} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {confirm, toast} from '@/ui/feedback'
import {dictLabel} from '@/utils/dict'
import type {
  Change,
  Conflict,
  CurrentConfig,
  NginxStatus,
  Preview,
  PublishResult,
  Step,
} from '@/types'
import {emptyFailure, readPublishFailure, type PublishFailure} from './publishErrors'

/** 状态自动刷新间隔：页面可见时每 30 秒刷新一次 */
const STATUS_REFRESH_MS = 30_000
/** 错误日志的行数选项（与接口上限 1000 对齐） */
export const LOG_LINE_OPTIONS = [50, 200, 500, 1000]

export type NginxPhase = '' | 'validating' | 'confirming' | 'publishing'

/** 状态卡：两端共用的数据形状（PC 渲染成卡片，手机渲染成列表行） */
export interface NginxCard {
  key: string
  label: string
  value: string
  note: string
  tone: 'ok' | 'warn' | 'bad' | 'mute' | 'info'
}

export interface NginxPageState {
  // 状态
  status: Ref<NginxStatus | null>
  current: Ref<CurrentConfig | null>
  preview: Ref<Preview | null>
  statusLoading: Ref<boolean>
  previewLoading: Ref<boolean>
  statusError: Ref<string | null>
  previewError: Ref<string | null>
  cards: ComputedRef<NginxCard[]>
  drifted: ComputedRef<boolean>
  // 操作权限
  canView: ComputedRef<boolean>
  canValidate: ComputedRef<boolean>
  canPublish: ComputedRef<boolean>
  canReload: ComputedRef<boolean>
  canLog: ComputedRef<boolean>
  // 预览面板
  viewTab: Ref<'next' | 'live'>
  previewText: ComputedRef<string>
  liveText: ComputedRef<string>
  previewHead: ComputedRef<string>
  validateOutput: Ref<string>
  validateLoading: Ref<boolean>
  refreshStatus: () => Promise<void>
  loadPreview: () => Promise<void>
  runValidate: () => Promise<void>
  // 发布流程
  phase: Ref<NginxPhase>
  publishOpen: Ref<boolean>
  failure: Ref<PublishFailure | null>
  ack: Ref<boolean>
  phaseText: ComputedRef<string>
  stepActive: ComputedRef<number>
  publishBusy: ComputedRef<boolean>
  canConfirm: ComputedRef<boolean>
  openPublish: () => Promise<void>
  rePreview: () => Promise<void>
  confirmPublish: () => Promise<void>
  // 错误日志
  logOpen: Ref<boolean>
  logLoading: Ref<boolean>
  logLines: Ref<number>
  logText: ComputedRef<string>
  openLog: () => void
  loadLog: () => Promise<void>
  setLogLines: (n: number) => void
  // 重载与跳转
  reloadBusy: Ref<boolean>
  reloadNginx: () => Promise<void>
  goPublishLog: () => void
  goHistory: () => void
  formatMs: (ms: number | null | undefined) => string
}

/** 视图组件收到的状态：useViewProps 解包后的形状（页面私有子组件的 props 用它） */
export type NginxPageView = ViewState<NginxPageState>

export function useNginxPage(): NginxPageState {
  const t = i18n.global.t
  const router = useRouter()
  const {can} = usePermission()

  const status = ref<NginxStatus | null>(null)
  const current = ref<CurrentConfig | null>(null)
  const preview = ref<Preview | null>(null)
  const statusLoading = ref(false)
  const previewLoading = ref(false)
  const statusError = ref<string | null>(null)
  const previewError = ref<string | null>(null)
  const viewTab = ref<'next' | 'live'>('next')
  const validateOutput = ref('')
  const validateLoading = ref(false)
  const phase = ref<NginxPhase>('')
  const publishOpen = ref(false)
  const failure = ref<PublishFailure | null>(null)
  const ack = ref(false)

  const canView = computed(() => can('nginx:config:view'))
  const canValidate = computed(() => can('nginx:config:validate'))
  const canPublish = computed(() => can('nginx:config:publish'))
  const canReload = computed(() => can('nginx:config:reload'))
  const canLog = computed(() => can('nginx:log:view'))

  /* ---------- 状态与线上配置 ---------- */
  async function refreshStatus() {
    const silent = status.value !== null // 已有数据时静默刷新，不闪加载态
    if (!silent) {
      statusLoading.value = true
      statusError.value = null
    }
    try {
      status.value = await nginxApi.status()
      statusError.value = null
    } catch (err) {
      // 静默刷新失败时保留旧数据，只在没有任何数据时才显示错误块
      if (!silent || status.value === null) statusError.value = errorText(err)
    } finally {
      statusLoading.value = false
    }
  }

  async function loadCurrent() {
    try {
      current.value = await nginxApi.currentConfig()
    } catch {
      // 线上内容是展示性的：Agent 不可达时显示占位说明
      current.value = null
    }
  }

  async function loadPreview() {
    previewLoading.value = true
    previewError.value = null
    try {
      preview.value = await nginxApi.preview()
    } catch (err) {
      previewError.value = errorText(err)
    } finally {
      previewLoading.value = false
    }
  }

  const drifted = computed(() => status.value?.drifted ?? current.value?.drifted ?? false)

  /* ---------- 上次校验：取发布记录里最近一次成功发布（发布前必须通过校验） ---------- */
  const lastValidate = ref<{publishedAt: string; ruleCount: number} | null>(null)

  async function loadLastValidate() {
    try {
      const page = await nginxApi.history({page: 1, page_size: 50})
      // 状态接口没有校验时间字段，这里用首条 success 记录的发布时间与规则数
      const hit = page.list.find((item) => item.status === 'success' && item.published_at) ?? null
      lastValidate.value = hit
        ? {publishedAt: hit.published_at ?? '', ruleCount: hit.rule_count}
        : null
    } catch {
      // 辅助信息：取不到时卡片显示占位，不打断页面
      lastValidate.value = null
    }
  }

  /* ---------- 状态卡：对齐原型的五张卡，两端共用一份 computed ---------- */
  const cards = computed<NginxCard[]>(() => {
    const s = status.value
    const reachable = s?.reachable ?? false
    const running = s?.running ?? false
    const lv = lastValidate.value
    const changes = preview.value?.changes ?? []
    const breakdown = (['added', 'modified', 'removed'] as const)
      .map((type) => ({
        type,
        n: changes.filter((c) => c.type === type).length,
      }))
      .filter(({n}) => n > 0)
      .map(({type, n}) => `${dictLabel('change', type)} ${n}`)
      .join(' · ')
    return [
      {
        key: 'run',
        label: t('proxy.nginx.card.run'),
        value: reachable
          ? running
            ? t('proxy.nginx.runOk')
            : t('proxy.nginx.runBad')
          : t('proxy.nginx.runUnknown'),
        note:
          reachable && running && s?.started_at
            ? t('proxy.nginx.serviceNote', {version: s.version ?? '—', time: s.started_at})
            : '',
        tone: !reachable ? 'warn' : running ? 'ok' : 'bad',
      },
      {
        key: 'current',
        label: t('proxy.nginx.card.current'),
        value:
          s?.current_version !== null && s?.current_version !== undefined
            ? t('common.version', {version: s.current_version})
            : t('proxy.nginx.currentNone'),
        note: s?.published_at
          ? t('proxy.nginx.currentNote', {time: s.published_at, by: s.published_by ?? '—'})
          : '',
        tone: 'info',
      },
      {
        key: 'pending',
        label: t('proxy.nginx.card.pending'),
        value: t('proxy.nginx.pendingCount', {n: s?.pending_changes ?? 0}),
        note: breakdown,
        tone: (s?.pending_changes ?? 0) > 0 ? 'warn' : 'ok',
      },
      {
        key: 'lastValidate',
        label: t('proxy.nginx.card.lastValidate'),
        value: lv ? t('proxy.nginx.validatePass') : '—',
        note: lv
          ? t('proxy.nginx.lastValidateNote', {
              time: formatRelative(lv.publishedAt) || lv.publishedAt,
              rules: t('proxy.field.ruleCount', {n: lv.ruleCount}),
            })
          : t('proxy.nginx.lastValidateNone'),
        tone: lv ? 'ok' : 'mute',
      },
      {
        key: 'agent',
        label: t('proxy.nginx.card.agent'),
        value: reachable ? t('proxy.nginx.agentOk') : t('proxy.nginx.agentBad'),
        note: reachable ? '' : t('proxy.nginx.agentNote'),
        tone: reachable ? 'ok' : 'bad',
      },
    ]
  })

  /* ---------- 预览面板 ---------- */
  const previewText = computed(() => preview.value?.content ?? '')
  const liveText = computed(() => current.value?.live_content ?? '')
  const previewHead = computed(() => {
    if (viewTab.value === 'live') {
      const time = current.value?.history?.published_at
      return time ? t('proxy.nginx.liveMeta', {time}) : t('proxy.nginx.liveNone')
    }
    return preview.value ? t('proxy.nginx.previewMeta', {version: preview.value.version_no}) : ''
  })

  async function ensurePreview(): Promise<Preview> {
    if (preview.value) return preview.value
    previewLoading.value = true
    previewError.value = null
    try {
      preview.value = await nginxApi.preview()
      return preview.value
    } catch (err) {
      previewError.value = errorText(err)
      throw err
    } finally {
      previewLoading.value = false
    }
  }

  /* 校验按钮：预览 → 校验，输出展示在预览面板下方 */
  async function runValidate() {
    if (validateLoading.value) return
    validateLoading.value = true
    validateOutput.value = ''
    try {
      const p = await ensurePreview()
      if (p.conflicts.length > 0) {
        void toast(t('proxy.nginx.conflictBlock'), 'error')
        return
      }
      await nginxApi.validate({rules_hash: p.rules_hash})
      void toast(t('proxy.nginx.validateOk'))
    } catch (err) {
      const f = readPublishFailure(err)
      validateOutput.value = f.output || f.detail || f.text
      void toast(f.text, 'error')
    } finally {
      validateLoading.value = false
    }
  }

  /* ---------- 发布流程：预览 → 校验 → 确认 → 发布 ---------- */
  async function runPreflight() {
    failure.value = null
    ack.value = false
    phase.value = 'validating'
    try {
      // 每次都重新预览：保证指纹与变更清单是最新的
      const p = await nginxApi.preview()
      preview.value = p
      validateOutput.value = ''
      const currentHash = current.value?.content_hash ?? null
      if (p.changes.length === 0 && currentHash !== null && currentHash === p.content_hash) {
        phase.value = ''
        publishOpen.value = false
        void toast(t('proxy.nginx.upToDate'), 'info')
        return
      }
      if (p.conflicts.length > 0) {
        phase.value = ''
        const f = emptyFailure()
        f.text = t('proxy.nginx.conflictBlock')
        f.conflicts = p.conflicts
        failure.value = f
        publishOpen.value = true // 弹层保持打开，把冲突展示给管理员
        return
      }
      await nginxApi.validate({rules_hash: p.rules_hash})
      phase.value = 'confirming'
    } catch (err) {
      phase.value = ''
      failure.value = readPublishFailure(err)
    }
  }

  async function openPublish() {
    if (phase.value !== '') return
    publishOpen.value = true
    await runPreflight()
  }

  async function rePreview() {
    if (phase.value !== '') return
    await runPreflight()
  }

  const publishBusy = computed(() => phase.value === 'publishing')
  const canConfirm = computed(() => ack.value && phase.value === 'confirming')
  const phaseText = computed(() => {
    if (phase.value === 'validating') return t('proxy.nginx.phaseValidating')
    if (phase.value === 'publishing') return t('proxy.nginx.phasePublishing')
    if (phase.value === 'confirming') return t('proxy.nginx.phaseConfirming')
    return ''
  })
  const stepActive = computed(() => (phase.value === '' ? 3 : phase.value === 'validating' ? 0 : 1))

  function formatMs(ms: number | null | undefined): string {
    if (ms === null || ms === undefined) return ''
    return ms < 1000
      ? t('common.ms', {n: ms})
      : t('proxy.nginx.durationSec', {n: (ms / 1000).toFixed(1)})
  }

  async function confirmPublish() {
    const p = preview.value
    if (!p || !canConfirm.value) return
    phase.value = 'publishing'
    try {
      const res: PublishResult = await nginxApi.publish({rules_hash: p.rules_hash, confirmed: true})
      phase.value = ''
      publishOpen.value = false
      void toast(
        t('proxy.nginx.publishSuccess', {
          version: t('common.version', {version: res.version_no}),
          duration: formatMs(res.duration_ms),
        }),
      )
      // 发布后四份数据都要刷新：状态、线上内容、预览（变更清单已清空）、上次校验
      void refreshStatus()
      void loadCurrent()
      void loadPreview()
      void loadLastValidate()
    } catch (err) {
      failure.value = readPublishFailure(err)
      phase.value = 'confirming'
    }
  }

  /* ---------- 错误日志 ---------- */
  const logOpen = ref(false)
  const logLoading = ref(false)
  const logLines = ref(200)
  const logData = ref<string[] | null>(null)
  const logText = computed(() => (logData.value ?? []).join('\n'))

  function openLog() {
    logOpen.value = true
    if (logData.value === null) void loadLog()
  }

  async function loadLog() {
    logLoading.value = true
    try {
      const res = await nginxApi.errorLog(logLines.value)
      logData.value = res.lines
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      logLoading.value = false
    }
  }

  function setLogLines(n: number) {
    logLines.value = n
    void loadLog()
  }

  /* ---------- 重载 ---------- */
  const reloadBusy = ref(false)

  async function reloadNginx() {
    if (reloadBusy.value) return
    const version =
      status.value?.current_version !== null && status.value?.current_version !== undefined
        ? t('common.version', {version: status.value.current_version})
        : t('proxy.nginx.currentNone')
    const ok = await confirm({
      title: t('proxy.nginx.reloadTitle'),
      message: t('proxy.nginx.reloadConfirm', {version}),
      confirmText: t('proxy.nginx.reloadBtn'),
    })
    if (!ok) return
    reloadBusy.value = true
    try {
      await nginxApi.reload()
      void toast(t('proxy.nginx.reloadOk'))
      void refreshStatus()
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      reloadBusy.value = false
    }
  }

  function goPublishLog() {
    void router.push('/admin/proxy/publish')
  }

  function goHistory() {
    void router.push('/admin/proxy/history')
  }

  /* 状态 30 秒自动刷新：仅页面可见时请求 */
  let timer: number | undefined
  function startAuto() {
    if (timer !== undefined) return
    timer = window.setInterval(() => {
      if (document.visibilityState === 'visible') void refreshStatus()
    }, STATUS_REFRESH_MS)
  }
  function stopAuto() {
    if (timer !== undefined) window.clearInterval(timer)
    timer = undefined
  }
  onMounted(() => {
    void refreshStatus()
    void loadCurrent()
    void loadPreview()
    void loadLastValidate()
    startAuto()
  })
  onScopeDispose(stopAuto)

  return {
    status,
    current,
    preview,
    statusLoading,
    previewLoading,
    statusError,
    previewError,
    cards,
    drifted,
    canView,
    canValidate,
    canPublish,
    canReload,
    canLog,
    viewTab,
    previewText,
    liveText,
    previewHead,
    validateOutput,
    validateLoading,
    refreshStatus,
    loadPreview,
    runValidate,
    phase,
    publishOpen,
    failure,
    ack,
    phaseText,
    stepActive,
    publishBusy,
    canConfirm,
    openPublish,
    rePreview,
    confirmPublish,
    logOpen,
    logLoading,
    logLines,
    logText,
    openLog,
    loadLog,
    setLogLines,
    reloadBusy,
    reloadNginx,
    goPublishLog,
    goHistory,
    formatMs,
  }
}

/** 变更清单的类型导出：视图与变更清单组件共用 */
export type {Change, Conflict, Step}
