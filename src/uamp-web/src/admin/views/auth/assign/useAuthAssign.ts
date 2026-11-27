// 授权权限分配页的全部逻辑：按授权码 / 按应用两个视角，结果等价。
// 按授权码：左侧选授权码，右侧按分组勾选应用（保存是整体替换语义）。
// 按应用：左侧选应用，右侧勾选授权码（每张授权码的已授权集合在选中应用时一次取回）。
// 保存按钮旁实时显示"将影响 N 个在线会话"；切换对象或离开页面时有未保存的修改先确认。
import {computed, onMounted, ref} from 'vue'
import type {ComputedRef, Ref} from 'vue'
import {onBeforeRouteLeave, useRoute} from 'vue-router'
import {appApi} from '@/api/admin/app'
import {authCodeApi} from '@/api/admin/authCode'
import {usePermission} from '@/composables/usePermission'
import {i18n} from '@/i18n'
import {errorText} from '@/i18n/errors'
import {confirm, toast} from '@/ui/feedback'
import type {AppTreeGroup} from '@/utils/appTree'
import type {Application, AuthCode} from '@/types'

export type AssignMode = 'code' | 'app'

export type AssignTreeGroup = AppTreeGroup

export interface AuthAssignPageState {
  mode: Ref<AssignMode>
  setMode: (mode: AssignMode) => Promise<void>
  codes: Ref<AuthCode[]>
  apps: Ref<Application[]>
  listLoading: Ref<boolean>
  listError: Ref<string | null>
  reloadList: () => Promise<void>
  keyword: Ref<string>
  shownCodes: ComputedRef<AuthCode[]>
  shownApps: ComputedRef<Application[]>
  currentCodeId: Ref<number | null>
  currentAppId: Ref<number | null>
  currentName: ComputedRef<string>
  currentSub: ComputedRef<string>
  selectCode: (id: number) => Promise<void>
  selectApp: (id: number) => Promise<void>
  /** 按授权码：右侧的应用树（按分组，停用的置灰） */
  treeGroups: Ref<AssignTreeGroup[]>
  rightLoading: Ref<boolean>
  rightError: Ref<string | null>
  reloadRight: () => Promise<void>
  checkedAppIds: Ref<number[]>
  isAppChecked: (id: number) => boolean
  toggleApp: (id: number, checked: boolean) => void
  isGroupAll: (group: AssignTreeGroup) => boolean
  isGroupSome: (group: AssignTreeGroup) => boolean
  toggleGroup: (group: AssignTreeGroup, checked: boolean) => void
  /** 按应用：右侧的授权码勾选 */
  isCodeChecked: (id: number) => boolean
  toggleCode: (id: number) => void
  checkedCount: ComputedRef<number>
  /** "将影响 N 个在线会话" */
  impactText: ComputedRef<string>
  dirty: ComputedRef<boolean>
  saving: Ref<boolean>
  canAssign: ComputedRef<boolean>
  save: () => Promise<void>
}

export function useAuthAssign(): AuthAssignPageState {
  const route = useRoute()
  const {can} = usePermission()
  const t = i18n.global.t

  const mode = ref<AssignMode>('code')
  const codes = ref<AuthCode[]>([])
  const apps = ref<Application[]>([])
  const listLoading = ref(false)
  const listError = ref<string | null>(null)
  const keyword = ref('')
  const saving = ref(false)
  const canAssign = computed(() => can('auth:code:assign'))

  const treeGroups = ref<AssignTreeGroup[]>([])
  const rightLoading = ref(false)
  const rightError = ref<string | null>(null)
  const currentCodeId = ref<number | null>(null)
  const currentAppId = ref<number | null>(null)

  /** 按授权码：勾选的应用与服务端已有集合（干净状态） */
  const checkedAppIds = ref<number[]>([])
  const originalAppIds = ref<number[]>([])
  /** 当前授权码的在线会话数（保存提示用） */
  const onlineSessions = ref(0)

  /** 按应用：每张授权码的完整授权集合（进入应用视角时一次取回） */
  const codeSets = ref<Map<number, number[]>>(new Map())
  /** 与干净状态不一致的授权码（有改动才保存） */
  const toggled = ref<Set<number>>(new Set())

  async function reloadList() {
    listLoading.value = true
    listError.value = null
    try {
      const [codeData, appData] = await Promise.all([
        authCodeApi.list({page: 1, page_size: 100}),
        appApi.listApps({page: 1, page_size: 100}),
      ])
      codes.value = codeData.list
      apps.value = appData.list
      buildTree()
    } catch (err) {
      listError.value = errorText(err)
    } finally {
      listLoading.value = false
    }
  }

  function buildTree() {
    const map = new Map<number | null, AssignTreeGroup>()
    for (const a of apps.value) {
      let g = map.get(a.group_id)
      if (!g) {
        g = {id: a.group_id, name: a.group_name || t('app.group.ungrouped'), apps: []}
        map.set(a.group_id, g)
      }
      g.apps.push({id: a.id, name: a.name, disabled: !a.is_active})
    }
    treeGroups.value = [...map.values()]
  }

  const shownCodes = computed(() => {
    const word = keyword.value.trim().toLowerCase()
    if (!word) return codes.value
    return codes.value.filter(
      (c) => c.name.toLowerCase().includes(word) || c.code_hint.toLowerCase().includes(word),
    )
  })

  const shownApps = computed(() => {
    const word = keyword.value.trim().toLowerCase()
    if (!word) return apps.value
    return apps.value.filter(
      (a) => a.name.toLowerCase().includes(word) || a.code.toLowerCase().includes(word),
    )
  })

  const currentCode = computed(() => codes.value.find((c) => c.id === currentCodeId.value) ?? null)
  const currentApp = computed(() => apps.value.find((a) => a.id === currentAppId.value) ?? null)

  const currentName = computed(() => currentCode.value?.name ?? currentApp.value?.name ?? '')
  const currentSub = computed(
    () => currentCode.value?.code_hint ?? currentApp.value?.access_path ?? '',
  )

  /* ---------- 按授权码 ---------- */

  async function loadCodeApps(id: number) {
    rightLoading.value = true
    rightError.value = null
    try {
      const res = await authCodeApi.getApplications(id)
      if (currentCodeId.value === id) {
        checkedAppIds.value = [...res.app_ids].sort((a, b) => a - b)
        originalAppIds.value = [...res.app_ids].sort((a, b) => a - b)
        onlineSessions.value = res.online_sessions
      }
    } catch (err) {
      rightError.value = errorText(err)
    } finally {
      rightLoading.value = false
    }
  }

  async function selectCode(id: number) {
    if (currentCodeId.value === id) return
    if (!(await mayDiscard())) return
    currentCodeId.value = id
    currentAppId.value = null
    toggled.value = new Set()
    checkedAppIds.value = []
    originalAppIds.value = []
    await loadCodeApps(id)
  }

  async function reloadRight() {
    if (currentCodeId.value !== null) await loadCodeApps(currentCodeId.value)
  }

  function isAppChecked(id: number): boolean {
    return checkedAppIds.value.includes(id)
  }

  function toggleApp(id: number, checked: boolean) {
    const has = checkedAppIds.value.includes(id)
    if (checked && !has) checkedAppIds.value = [...checkedAppIds.value, id]
    else if (!checked && has) checkedAppIds.value = checkedAppIds.value.filter((x) => x !== id)
  }

  function isGroupAll(group: AssignTreeGroup): boolean {
    return group.apps.every((a) => isAppChecked(a.id))
  }

  function isGroupSome(group: AssignTreeGroup): boolean {
    return group.apps.some((a) => isAppChecked(a.id))
  }

  /** 勾分组 = 勾选组内全部可勾选的应用；停用的置灰应用保持原状 */
  function toggleGroup(group: AssignTreeGroup, checked: boolean) {
    const next = new Set(checkedAppIds.value)
    for (const a of group.apps) {
      if (a.disabled) continue
      if (checked) next.add(a.id)
      else next.delete(a.id)
    }
    checkedAppIds.value = [...next].sort((a, b) => a - b)
  }

  /* ---------- 按应用 ---------- */

  /** 选中应用后：并行取回全部授权码的授权集合（用于勾选状态与"只保存有改动的"） */
  async function loadCodeSets() {
    rightLoading.value = true
    rightError.value = null
    try {
      const results = await Promise.all(
        codes.value.map(async (c) => {
          const res = await authCodeApi.getApplications(c.id)
          return [c.id, res.app_ids] as const
        }),
      )
      codeSets.value = new Map(results)
      toggled.value = new Set()
    } catch (err) {
      rightError.value = errorText(err)
      codeSets.value = new Map()
    } finally {
      rightLoading.value = false
    }
  }

  async function selectApp(id: number) {
    if (currentAppId.value === id) return
    if (!(await mayDiscard())) return
    currentAppId.value = id
    currentCodeId.value = null
    if (codes.value.length > 0) await loadCodeSets()
  }

  /** 授权码当前是否包含所选应用（原始状态 ⊕ 本地改动） */
  function isCodeChecked(id: number): boolean {
    const base = codeSets.value.get(id)?.includes(currentAppId.value ?? -1) ?? false
    return toggled.value.has(id) ? !base : base
  }

  function toggleCode(id: number) {
    const base = codeSets.value.get(id)?.includes(currentAppId.value ?? -1) ?? false
    const next = new Set(toggled.value)
    // 与干净状态一致时不需要改：从差异集合里去掉
    if (next.has(id)) next.delete(id)
    else next.add(id)
    // 若翻回原始状态，撤掉记录
    const nowChecked = next.has(id) ? !base : base
    if (nowChecked === base) next.delete(id)
    toggled.value = next
  }

  const dirty = computed(() => {
    if (mode.value === 'code') {
      return (
        JSON.stringify([...checkedAppIds.value].sort((a, b) => a - b)) !==
        JSON.stringify(originalAppIds.value)
      )
    }
    return toggled.value.size > 0
  })

  const checkedCount = computed(() => {
    if (mode.value === 'code') return checkedAppIds.value.length
    return codes.value.filter((c) => isCodeChecked(c.id)).length
  })

  const impactText = computed(() => {
    if (mode.value === 'code') return t('auth.assign.impact', {n: onlineSessions.value})
    const sum = codes.value
      .filter((c) => isCodeChecked(c.id))
      .reduce((total, c) => total + c.online_sessions, 0)
    return t('auth.assign.impact', {n: sum})
  })

  /** 有未保存的修改时先确认；返回是否可以继续（丢弃修改） */
  async function mayDiscard(): Promise<boolean> {
    if (!dirty.value) return true
    return confirm({
      title: t('app.menu.unsavedTitle'),
      message: t('auth.assign.leaveConfirm'),
      confirmText: t('common.discard'),
      danger: true,
    })
  }

  async function setMode(next: AssignMode) {
    if (mode.value === next) return
    if (!(await mayDiscard())) return
    mode.value = next
    currentCodeId.value = null
    currentAppId.value = null
    keyword.value = ''
    toggled.value = new Set()
    checkedAppIds.value = []
    originalAppIds.value = []
    onlineSessions.value = 0
  }

  async function save() {
    if (!canAssign.value || saving.value) return
    saving.value = true
    try {
      if (mode.value === 'code') {
        const id = currentCodeId.value
        if (id === null) return
        if (checkedAppIds.value.length === 0) {
          // 一个授权码必须至少有一张可访问的应用，否则无法通过验证
          const ok = await confirm({
            title: t('auth.assign.lastAppTitle'),
            message: t('auth.assign.lastAppWarn'),
            confirmText: t('common.confirm'),
          })
          if (!ok) return
        }
        const res = await authCodeApi.assignApplications(id, checkedAppIds.value)
        originalAppIds.value = [...checkedAppIds.value]
        onlineSessions.value = res.affected_sessions
        void toast(t('auth.assign.saved', {n: res.affected_sessions}))
      } else {
        const appId = currentAppId.value
        if (appId === null) return
        // 只提交有改动的授权码
        const changed = codes.value.filter((c) => toggled.value.has(c.id))
        await Promise.all(
          changed.map((c) => {
            const base = codeSets.value.get(c.id) ?? []
            const next = base.includes(appId)
              ? base.filter((x) => x !== appId)
              : [...base, appId].sort((a, b) => a - b)
            return authCodeApi.assignApplications(c.id, next).then(() => {
              codeSets.value.set(c.id, next)
            })
          }),
        )
        toggled.value = new Set()
        void toast(t('auth.assign.savedMany', {n: changed.length}))
      }
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      saving.value = false
    }
  }

  // 离开页面有未保存的修改时先确认
  onBeforeRouteLeave(async () => {
    if (!dirty.value) return true
    return confirm({
      title: t('app.menu.unsavedTitle'),
      message: t('auth.assign.leaveConfirm'),
      confirmText: t('common.discard'),
      danger: true,
    })
  })

  onMounted(async () => {
    await reloadList()
    // 工作台 / 授权码列表带过来的预选：?code=<id> 或 ?app=<id>
    const codeId = Number(route.query.code)
    const appId = Number(route.query.app)
    if (Number.isInteger(codeId) && codeId > 0 && codes.value.some((c) => c.id === codeId)) {
      mode.value = 'code'
      currentCodeId.value = codeId
      await loadCodeApps(codeId)
    } else if (Number.isInteger(appId) && appId > 0 && apps.value.some((a) => a.id === appId)) {
      mode.value = 'app'
      currentAppId.value = appId
      if (codes.value.length > 0) await loadCodeSets()
    } else if (codes.value.length > 0) {
      // 没带参数：默认选中第一张授权码，右侧直接加载它的授权
      mode.value = 'code'
      currentCodeId.value = codes.value[0].id
      await loadCodeApps(codes.value[0].id)
    }
  })

  return {
    mode,
    setMode,
    codes,
    apps,
    listLoading,
    listError,
    reloadList,
    keyword,
    shownCodes,
    shownApps,
    currentCodeId,
    currentAppId,
    currentName,
    currentSub,
    selectCode,
    selectApp,
    treeGroups,
    rightLoading,
    rightError,
    reloadRight,
    checkedAppIds,
    isAppChecked,
    toggleApp,
    isGroupAll,
    isGroupSome,
    toggleGroup,
    isCodeChecked,
    toggleCode,
    checkedCount,
    impactText,
    dirty,
    saving,
    canAssign,
    save,
  }
}
