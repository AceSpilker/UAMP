// 应用菜单管理页的全部逻辑：把门户菜单（分组 → 应用）加载成本地可编辑树，
// 排序 / 显隐 / 分组归属都先留在页面上（dirty），保存时整批提交；离开页面有未保存修改时先确认。
// PC 另有右侧的门户实时预览：选一张授权码，只显示它可访问且"显示在门户"的应用。
import {computed, onMounted, ref} from 'vue'
import type {ComputedRef, Ref} from 'vue'
import {onBeforeRouteLeave} from 'vue-router'
import {appApi} from '@/api/admin/app'
import {authCodeApi} from '@/api/admin/authCode'
import {usePermission} from '@/composables/usePermission'
import {i18n} from '@/i18n'
import {errorText} from '@/i18n/errors'
import {confirm, toast} from '@/ui/feedback'
import type {AuthCode, MenuApp, MenuGroup, PortalMenuConfig, PortalMenuSaveInput} from '@/types'

/** 本地可编辑的分组：id 为 null 表示"未分组"伪分组（排在最后，保存时 group_id 为 null） */
export interface EditGroup {
  id: number | null
  code: string
  name: string
  icon: string
  isActive: boolean
  apps: MenuApp[]
}

export interface PreviewGroup {
  id: number | null
  name: string
  apps: MenuApp[]
}

export interface AppMenuPageState {
  groups: Ref<EditGroup[]>
  loading: Ref<boolean>
  error: Ref<string | null>
  dirty: ComputedRef<boolean>
  saving: Ref<boolean>
  canSave: ComputedRef<boolean>
  /** 未分组伪分组是否存在（始终排在 groups 末尾） */
  hasUngrouped: ComputedRef<boolean>
  /** 真分组的最后一项在 groups 里的下标（-1 表示没有真分组） */
  lastRealIndex: ComputedRef<number>
  reload: () => Promise<void>
  moveGroup: (index: number, dir: -1 | 1) => void
  moveApp: (groupIndex: number, appIndex: number, dir: -1 | 1) => void
  /** 把应用移到 groups[targetIndex]（未分组的下标也走这里） */
  moveToGroup: (app: MenuApp, targetIndex: number) => void
  save: () => Promise<void>
  revert: () => void
  /** 移动到分组的选择项（真分组 + 未分组），value 是 groups 的下标 */
  groupMoveOptions: ComputedRef<{label: string; value: number}[]>
  /** 某个应用当前所在分组的下标（选择器的当前值） */
  groupIndexOf: (app: MenuApp) => number
  /* ---------- 门户预览（PC） ---------- */
  canPreview: ComputedRef<boolean>
  codes: Ref<AuthCode[]>
  codesLoading: Ref<boolean>
  previewCodeId: Ref<number | null>
  previewLoading: Ref<boolean>
  previewGroups: ComputedRef<PreviewGroup[]>
  previewCount: ComputedRef<number>
  previewCodeName: ComputedRef<string>
  /** id 传 null 表示清除选择（回到只显示编辑区） */
  selectPreviewCode: (id: number | null) => Promise<void>
}

export function useAppMenu(): AppMenuPageState {
  const {can} = usePermission()
  const t = i18n.global.t

  const groups = ref<EditGroup[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const saving = ref(false)
  const canSave = computed(() => can('app:menu:update'))
  const canPreview = computed(() => can('auth:code:list') && can('auth:code:view'))

  /** 服务端原始配置：撤销时从这里重建 */
  const rawConfig = ref<PortalMenuConfig | null>(null)
  /** 干净状态的序列化结果：与当前序列化不同即视为有未保存的修改 */
  const baseline = ref('')

  function build(config: PortalMenuConfig) {
    const realGroups: EditGroup[] = [...config.groups]
      .sort((a, b) => a.sort - b.sort)
      .map((g: MenuGroup) => ({
        id: g.id,
        code: g.code,
        name: g.name,
        icon: g.icon,
        isActive: g.is_active,
        apps: [...g.apps].sort((a, b) => a.sort - b.sort),
      }))
    if (config.ungrouped.length > 0) {
      realGroups.push({
        id: null,
        code: '',
        name: t('app.group.ungrouped'),
        icon: '',
        isActive: true,
        apps: [...config.ungrouped].sort((a, b) => a.sort - b.sort),
      })
    }
    groups.value = realGroups
    baseline.value = serialize()
  }

  /** 序列化当前编辑状态：顺序、显隐、分组归属都参与比较 */
  function serialize(): string {
    return JSON.stringify(
      groups.value.map((g) => ({
        id: g.id,
        apps: g.apps.map((a) => ({id: a.id, show: a.show_in_portal, gid: a.group_id})),
      })),
    )
  }

  const dirty = computed(() => serialize() !== baseline.value)
  const hasUngrouped = computed(() => groups.value[groups.value.length - 1]?.id === null)
  const lastRealIndex = computed(() => {
    const list = groups.value
    if (list.length === 0) return -1
    return hasUngrouped.value ? list.length - 2 : list.length - 1
  })

  async function reload() {
    loading.value = true
    error.value = null
    try {
      const config = await appApi.getPortalMenu()
      rawConfig.value = config
      build(config)
    } catch (err) {
      error.value = errorText(err)
      groups.value = []
    } finally {
      loading.value = false
    }
  }

  function moveGroup(index: number, dir: -1 | 1) {
    const to = index + dir
    // 未分组伪分组固定在最后：只在真分组之间换位
    if (index < 0 || index > lastRealIndex.value || to < 0 || to > lastRealIndex.value) return
    const list = groups.value
    const [moved] = list.splice(index, 1)
    list.splice(to, 0, moved)
  }

  function moveApp(groupIndex: number, appIndex: number, dir: -1 | 1) {
    const apps = groups.value[groupIndex]?.apps
    if (!apps) return
    const to = appIndex + dir
    if (to < 0 || to >= apps.length) return
    const [moved] = apps.splice(appIndex, 1)
    apps.splice(to, 0, moved)
  }

  function moveToGroup(app: MenuApp, targetIndex: number) {
    const target = groups.value[targetIndex]
    if (!target) return
    if (target.apps.includes(app)) return
    for (const g of groups.value) {
      const i = g.apps.indexOf(app)
      if (i >= 0) g.apps.splice(i, 1)
    }
    app.group_id = target.id
    target.apps.push(app)
  }

  const groupMoveOptions = computed(() => groups.value.map((g, i) => ({label: g.name, value: i})))

  function groupIndexOf(app: MenuApp): number {
    return groups.value.findIndex((g) => g.id === app.group_id)
  }

  async function save() {
    if (!canSave.value || !dirty.value) return
    saving.value = true
    try {
      const realGroups = groups.value.filter((g) => g.id !== null)
      const apps: PortalMenuSaveInput['apps'] = []
      for (const g of groups.value) {
        g.apps.forEach((a, i) => {
          apps.push({
            id: a.id,
            sort: (i + 1) * 10,
            show_in_portal: a.show_in_portal,
            group_id: g.id,
          })
        })
      }
      await appApi.savePortalMenu({
        groups: realGroups.map((g, i) => ({id: g.id as number, sort: (i + 1) * 10})),
        apps,
      })
      baseline.value = serialize()
      void toast(t('app.menu.savedToast'))
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      saving.value = false
    }
  }

  function revert() {
    if (rawConfig.value) build(rawConfig.value)
    void toast(t('app.menu.revertedToast'), 'info')
  }

  /* ---------- 门户预览（PC）：按一张授权码的授权范围过滤当前编辑结果 ---------- */

  const codes = ref<AuthCode[]>([])
  const codesLoading = ref(false)
  const previewCodeId = ref<number | null>(null)
  const previewLoading = ref(false)
  /** 选中的授权码可访问的应用 id 集合 */
  const previewAppIds = ref<number[]>([])

  const previewGroups = computed<PreviewGroup[]>(() =>
    groups.value
      .map((g) => ({
        id: g.id,
        name: g.name,
        apps: g.apps.filter(
          (a) => a.show_in_portal && a.is_active && previewAppIds.value.includes(a.id),
        ),
      }))
      .filter((g) => g.apps.length > 0),
  )

  const previewCount = computed(() =>
    previewGroups.value.reduce((sum, g) => sum + g.apps.length, 0),
  )

  const previewCodeName = computed(() => {
    const code = codes.value.find((c) => c.id === previewCodeId.value)
    return code?.name ?? ''
  })

  async function loadCodes() {
    codesLoading.value = true
    try {
      const data = await authCodeApi.list({page: 1, page_size: 100})
      codes.value = data.list
      // 默认选中第一张授权码，预览直接渲染（仍可手动切换 / 清除）
      if (previewCodeId.value === null && codes.value.length > 0) {
        await selectPreviewCode(codes.value[0].id)
      }
    } catch {
      // 预览是辅助功能：取不到授权码就只显示编辑区
      codes.value = []
    } finally {
      codesLoading.value = false
    }
  }

  async function selectPreviewCode(id: number | null) {
    previewCodeId.value = id
    previewAppIds.value = []
    if (id === null) return
    previewLoading.value = true
    try {
      const res = await authCodeApi.getApplications(id)
      previewAppIds.value = res.app_ids
    } catch (err) {
      void toast(errorText(err), 'error')
    } finally {
      previewLoading.value = false
    }
  }

  // 离开页面有未保存的修改时先确认（PC 与手机共用）
  onBeforeRouteLeave(async () => {
    if (!dirty.value) return true
    return confirm({
      title: t('app.menu.unsavedTitle'),
      message: t('app.menu.leaveConfirm'),
      confirmText: t('common.discard'),
      danger: true,
    })
  })

  onMounted(() => {
    void reload()
    if (canPreview.value) void loadCodes()
  })

  return {
    groups,
    loading,
    error,
    dirty,
    saving,
    canSave,
    hasUngrouped,
    lastRealIndex,
    reload,
    moveGroup,
    moveApp,
    moveToGroup,
    save,
    revert,
    groupMoveOptions,
    groupIndexOf,
    canPreview,
    codes,
    codesLoading,
    previewCodeId,
    previewLoading,
    previewGroups,
    previewCount,
    previewCodeName,
    selectPreviewCode,
  }
}

/** 授权码下拉 / 列表里的一行说明文字：名称 + 掩码（code_hint 已是掩码，原样展示） */
export function codeLabel(code: AuthCode): string {
  return `${code.name} · ${code.code_hint}`
}
