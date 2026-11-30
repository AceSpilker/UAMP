// 系统参数页的全部逻辑：按分组读取、草稿与脏跟踪、逐类型编辑、批量保存（先本地校验再整批提交）、撤销、离开页面守卫。
// 保存只提交被修改的项 {items: [{config_key, config_value}]}；本地先校验 int 范围与 json 格式（红字就地显示），
// 服务端仍会整批校验并返回字段级错误（回填到值下方）。
import {computed, nextTick, onMounted, reactive, ref, watch, type ComputedRef, type Ref} from 'vue'
import {onBeforeRouteLeave} from 'vue-router'
import {configApi} from '@/api/admin/config'
import {errorText, fieldErrors} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {usePermission} from '@/composables/usePermission'
import {confirm, revealFirstError, toast} from '@/ui/feedback'
import type {ConfigGroup, ConfigItem} from '@/types'

/** 草稿值的表示：string 原样、int 数字、bool 布尔、json 数组按"每行一项"的文本、其余 json 是格式化后的文本 */
export type DraftValue = string | number | boolean | null

/** int 参数的取值范围（与后端定义一致；接口本身不下发 min/max，这里按文档内置） */
const INT_RANGES: Record<string, {min?: number; max?: number}> = {
  'session.default_duration_minutes': {min: 1},
  'session.max_duration_minutes': {min: 1},
  'authcode.verify_fail_limit': {min: 1, max: 1000},
  'authcode.verify_fail_window_minutes': {min: 1, max: 1440},
  'authcode.verify_lock_minutes': {min: 1, max: 1440},
  'security.admin_login_fail_limit': {min: 1, max: 1000},
  'security.admin_login_lock_minutes': {min: 1, max: 1440},
  'log.access_retention_days': {min: 7, max: 3650},
  'log.operation_retention_days': {min: 30, max: 3650},
  'log.usage_retention_days': {min: 7, max: 3650},
  'log.session_retention_days': {min: 7, max: 3650},
  'health.check_interval_seconds': {min: 10, max: 3600},
  'health.timeout_seconds': {min: 1, max: 60},
  'health.failure_threshold': {min: 1, max: 100},
  'health.record_retention_days': {min: 1, max: 3650},
  'health.anomaly_retention_days': {min: 1, max: 3650},
  'app.icon_probe_timeout_seconds': {min: 1, max: 30},
}

/** string 参数的可选值（接口不下发 choices，这里按后端定义内置） */
const CHOICES: Record<string, string[]> = {
  'platform.default_locale': ['zh-CN', 'en-US'],
}

function toDraft(item: ConfigItem): DraftValue {
  const value = item.config_value
  if (item.value_type === 'bool') return Boolean(value)
  if (item.value_type === 'int') {
    const num = Number(value)
    return Number.isFinite(num) ? num : 0
  }
  if (item.value_type === 'json') {
    return Array.isArray(value)
      ? value.map((entry) => String(entry)).join('\n')
      : JSON.stringify(value ?? null, null, 2)
  }
  return String(value ?? '')
}

/** 草稿 → 请求里的字符串值（契约 ConfigSaveInput 的 config_value 是字符串） */
function toPayload(item: ConfigItem, value: DraftValue): string {
  if (item.value_type === 'bool') return value === true || value === 'true' ? 'true' : 'false'
  if (item.value_type === 'int') {
    const num = Number(value)
    return Number.isFinite(num) ? String(Math.round(num)) : String(value ?? '')
  }
  if (item.value_type === 'json') {
    // 每行一项的文本 → JSON 数组（服务端按 JSON 解析后逐项校验；空行忽略）
    const lines = String(value ?? '')
      .split('\n')
      .map((line) => line.trim())
      .filter((line) => line !== '')
    return JSON.stringify(lines)
  }
  return String(value ?? '')
}

export interface SystemConfigPageState {
  groups: Ref<ConfigGroup[]>
  loading: Ref<boolean>
  refreshing: Ref<boolean>
  error: Ref<string | null>
  hasData: Ref<boolean>
  load: () => Promise<void>
  refresh: () => Promise<void>
  /** 当前高亮的分组（左侧导航点击） */
  current: Ref<string>
  selectGroup: (key: string) => void
  registerGroup: (key: string, el: unknown) => void
  /** 草稿与脏跟踪 */
  draft: Record<string, DraftValue>
  setDraft: (key: string, value: unknown) => void
  changedCount: ComputedRef<number>
  changedKeys: ComputedRef<string[]>
  changedGroups: ComputedRef<string[]>
  isChanged: (key: string) => boolean
  isRestored: (item: ConfigItem) => boolean
  itemError: (key: string) => string
  /** 编辑辅助 */
  rangeOf: (item: ConfigItem) => {min?: number; max?: number}
  /** int 的实际上限（默认会话时长受"最大会话时长"的当前值约束） */
  maxOf: (item: ConfigItem) => number | undefined
  choicesOf: (item: ConfigItem) => string[]
  /** 保存与撤销 */
  saving: Ref<boolean>
  canUpdate: ComputedRef<boolean>
  save: () => Promise<void>
  revert: () => Promise<void>
  /** 手机端：点参数值弹出编辑 */
  editTarget: Ref<ConfigItem | null>
  editValue: Ref<string>
  /** 编辑值与参数原值不同：关闭弹层（遮罩）时先确认 */
  editDirty: ComputedRef<boolean>
  /** 手机编辑弹层的错误提示（int 范围 / json 格式不合法时显示在输入框下方） */
  editError: Ref<string>
  openEdit: (item: ConfigItem) => void
  submitEdit: () => void
}

export function useSystemConfig(): SystemConfigPageState {
  const {can} = usePermission()
  const t = i18n.global.t

  const groups = ref<ConfigGroup[]>([])
  const loading = ref(false)
  const refreshing = ref(false)
  const error = ref<string | null>(null)
  const loaded = ref(false)
  const current = ref('')
  const saving = ref(false)

  const draft = reactive<Record<string, DraftValue>>({})
  const originals = reactive<Record<string, DraftValue>>({})
  const defaults = reactive<Record<string, DraftValue>>({})
  const itemErrors = reactive<Record<string, string>>({})

  const allItems = computed<ConfigItem[]>(() => groups.value.flatMap((group) => group.items))

  async function load() {
    if (loading.value) return
    loading.value = true
    error.value = null
    try {
      const data = await configApi.list()
      groups.value = data.groups
      loaded.value = true
      for (const item of allItems.value) {
        originals[item.config_key] = toDraft(item)
        defaults[item.config_key] = toDraft({...item, config_value: item.default})
        // 重新加载（保存成功后）以服务端的值为准：直接覆盖未在编辑中的草稿
        draft[item.config_key] = toDraft(item)
      }
      for (const key of Object.keys(itemErrors)) delete itemErrors[key]
      if (!current.value && groups.value.length > 0) current.value = groups.value[0].group
      if (!groups.value.some((group) => group.group === current.value) && groups.value.length > 0) {
        current.value = groups.value[0].group
      }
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

  function setDraft(key: string, value: unknown) {
    draft[key] = value as DraftValue
  }

  const changedKeys = computed(() =>
    Object.keys(draft).filter((key) => draft[key] !== originals[key]),
  )
  const changedCount = computed(() => changedKeys.value.length)
  const changedGroups = computed(() => {
    const keys = new Set(changedKeys.value)
    return groups.value
      .filter((group) => group.items.some((item) => keys.has(item.config_key)))
      .map((group) => group.group)
  })

  const isChanged = (key: string) => draft[key] !== originals[key]
  const itemError = (key: string) => itemErrors[key] ?? ''

  /** 改回了默认值：显示"已恢复默认值" */
  function isRestored(item: ConfigItem): boolean {
    return isChanged(item.config_key) && draft[item.config_key] === defaults[item.config_key]
  }

  function rangeOf(item: ConfigItem): {min?: number; max?: number} {
    return INT_RANGES[item.config_key] ?? {}
  }

  /** 默认会话时长不能超过最大会话时长（跨参数约束，与后端一致） */
  function maxOf(item: ConfigItem): number | undefined {
    const range = rangeOf(item)
    if (item.config_key === 'session.default_duration_minutes') {
      const max = Number(draft['session.max_duration_minutes'])
      if (Number.isFinite(max) && max > 0) return max
    }
    return range.max
  }

  function choicesOf(item: ConfigItem): string[] {
    return CHOICES[item.config_key] ?? []
  }

  /** 单项草稿的本地校验：返回错误文案（'' 表示通过），规则与服务端保持一致 */
  function validateItem(item: ConfigItem): string {
    const value = draft[item.config_key]
    if (item.value_type === 'int') {
      const num = Number(value)
      if (value === null || value === '' || !Number.isInteger(num)) return t('system.config.errInt')
      const range = rangeOf(item)
      const max = maxOf(item)
      if (range.min !== undefined && num < range.min)
        return t('system.config.errMin', {min: range.min})
      if (max !== undefined && num > max) return t('system.config.errMax', {max})
      return ''
    }
    if (item.value_type === 'json') {
      // 每行一项：空行忽略；条数与单条长度与服务端一致
      const lines = String(value ?? '')
        .split('\n')
        .map((line) => line.trim())
        .filter((line) => line !== '')
      if (lines.length > 500) return t('system.config.errJsonMany', {n: 500})
      const idx = lines.findIndex((line) => line.length > 253)
      if (idx >= 0) return t('system.config.errJsonLine', {n: idx + 1})
      return ''
    }
    const text = String(value ?? '').trim()
    const choices = choicesOf(item)
    if (choices.length > 0 && !choices.includes(text))
      return t('system.config.errChoice', {choices: choices.join(', ')})
    return ''
  }

  // ---------------- 保存与撤销

  const canUpdate = computed(() => can('system:config:update'))

  async function save() {
    if (saving.value || changedCount.value === 0) return
    const changed = allItems.value.filter((item) => !item.is_readonly && isChanged(item.config_key))
    // 先本地过一遍（int 范围、json 每行长度、可选值）：不合法就地把红字标在值下方，不发请求
    const localErrors: Record<string, string> = {}
    for (const item of changed) {
      const problem = validateItem(item)
      if (problem) localErrors[item.config_key] = problem
    }
    if (Object.keys(localErrors).length > 0) {
      for (const [key, message] of Object.entries(localErrors)) itemErrors[key] = message
      toast(t('system.config.savePartialFail', {n: Object.keys(localErrors).length}), 'error')
      nextTick(revealFirstError) // 滚动并聚焦到第一个出错字段
      return
    }
    const items = changed.map((item) => ({
      config_key: item.config_key,
      config_value: toPayload(item, draft[item.config_key]),
    }))
    if (items.length === 0) return
    saving.value = true
    try {
      await configApi.save({items})
      toast(t('system.config.savedDone', {n: items.length}))
      await load() // 重新拉取：后端会规范化取值（如网段写法）
    } catch (err) {
      const errors = fieldErrors(err)
      if (Object.keys(errors).length > 0) {
        // 一项不合法整批不保存：字段级错误标在对应的值旁边，并给一句汇总
        for (const [key, message] of Object.entries(errors)) itemErrors[key] = message
        toast(t('system.config.savePartialFail', {n: Object.keys(errors).length}), 'error')
      } else {
        toast(errorText(err), 'error')
      }
    } finally {
      saving.value = false
    }
  }

  async function revert() {
    if (changedCount.value === 0) return
    for (const key of Object.keys(draft)) draft[key] = originals[key]
    for (const key of Object.keys(itemErrors)) delete itemErrors[key]
    toast(t('system.config.revertDone'), 'info')
  }

  // 有未保存的修改时，离开页面前先确认（跨过断点换视图不触发路由离开，不受影响）
  onBeforeRouteLeave(async () => {
    if (changedCount.value === 0) return true
    return confirm({
      title: t('system.config.leaveTitle'),
      message: t('system.config.leaveConfirm'),
      danger: true,
    })
  })

  // ---------------- 左侧分组导航（PC）：点击滚动到对应分组 ----------------

  const groupEls = new Map<string, HTMLElement>()

  function registerGroup(key: string, el: unknown) {
    if (el instanceof HTMLElement) groupEls.set(key, el)
    else groupEls.delete(key)
  }

  function selectGroup(key: string) {
    current.value = key
    groupEls.get(key)?.scrollIntoView({behavior: 'smooth', block: 'start'})
  }

  // ---------------- 手机端：点参数值弹出编辑 ----------------

  const editTarget = ref<ConfigItem | null>(null)
  const editValue = ref('')
  // 打开编辑弹层时的原值快照：遮罩关闭时的"未保存"判断依据
  let editOriginal = ''
  const editDirty = computed(() => editTarget.value !== null && editValue.value !== editOriginal)
  const editError = ref('')

  function openEdit(item: ConfigItem) {
    if (item.is_readonly || item.value_type === 'bool') return
    editTarget.value = item
    editValue.value = String(draft[item.config_key] ?? '')
    editOriginal = editValue.value // 记录原值：遮罩关闭时以此判断"有没有改过"
    editError.value = ''
  }

  // 弹层里改动就清掉上次的错误提示
  watch(editValue, () => {
    if (editError.value) editError.value = ''
  })

  /** 弹层里先就地校验（int 范围 / json 格式），不合法标红字留在弹层里，合法才写回草稿 */
  function submitEdit() {
    const item = editTarget.value
    if (!item) return
    if (item.value_type === 'int') {
      const num = Number(editValue.value)
      if (editValue.value.trim() === '' || !Number.isInteger(num)) {
        editError.value = t('system.config.errInt')
        return
      }
      const range = rangeOf(item)
      const max = maxOf(item)
      if (range.min !== undefined && num < range.min) {
        editError.value = t('system.config.errMin', {min: range.min})
        nextTick(revealFirstError)
        return
      }
      if (max !== undefined && num > max) {
        editError.value = t('system.config.errMax', {max})
        nextTick(revealFirstError)
        return
      }
      setDraft(item.config_key, num)
    } else if (item.value_type === 'json') {
      const lines = editValue.value
        .split('\n')
        .map((line) => line.trim())
        .filter((line) => line !== '')
      if (lines.length > 500) {
        editError.value = t('system.config.errJsonMany', {n: 500})
        nextTick(revealFirstError)
        return
      }
      const idx = lines.findIndex((line) => line.length > 253)
      if (idx >= 0) {
        editError.value = t('system.config.errJsonLine', {n: idx + 1})
        nextTick(revealFirstError)
        return
      }
      setDraft(item.config_key, editValue.value)
    } else {
      setDraft(item.config_key, editValue.value)
    }
    editTarget.value = null
  }

  // 有红字的项随输入实时重校验：改对了红字立即消失，改错了换成新的提示
  watch(draft, () => {
    for (const key of Object.keys(itemErrors)) {
      const item = allItems.value.find((entry) => entry.config_key === key)
      if (!item) {
        delete itemErrors[key]
        continue
      }
      const problem = validateItem(item)
      if (problem) itemErrors[key] = problem
      else delete itemErrors[key]
    }
  })

  onMounted(() => {
    void load()
  })

  return {
    groups,
    loading,
    refreshing,
    error,
    hasData: computed(() => loaded.value),
    load,
    refresh,
    current,
    selectGroup,
    registerGroup,
    draft,
    setDraft,
    changedCount,
    changedKeys,
    changedGroups,
    isChanged,
    isRestored,
    itemError,
    rangeOf,
    maxOf,
    choicesOf,
    saving,
    canUpdate,
    save,
    revert,
    editTarget,
    editDirty,
    editValue,
    editError,
    openEdit,
    submitEdit,
  }
}
