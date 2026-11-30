// 应用分组页的全部逻辑：分组列表（接口不分页）、按关键字本地过滤、启停、
// 排序（上移 / 下移：本地重排后整批提交）、新增 / 编辑（字段少：PC 对话框、手机底部弹层，共用同一份表单状态）与删除。
// 表单校验时机：点保存才校验（红字就地显示在字段下方）；红字出现后随输入实时重校验、改对了立即消失。
import {computed, nextTick, onMounted, reactive, ref, watch} from 'vue'
import type {ComputedRef, Ref} from 'vue'
import {appApi} from '@/api/admin/app'
import {usePermission} from '@/composables/usePermission'
import {i18n} from '@/i18n'
import {errorText, fieldErrors as toFieldErrors} from '@/i18n/errors'
import {confirm, revealFirstError, toast} from '@/ui/feedback'
import type {AppGroup} from '@/types'

/** 分组表单（6 个字段，两端共用同一份状态） */
export interface GroupFormModel {
  code: string
  name: string
  icon: string
  description: string
  sort: string // 输入用字符串，提交前转数字
  is_active: boolean
}

/** 分组行 + 服务端尚未提供的创建人字段（后端补上后即直接显示） */
export type GroupRow = AppGroup & {created_by?: string | number}

export interface AppGroupPageState {
  keyword: Ref<string>
  /** 状态筛选：'' = 全部 */
  activeFilter: Ref<'' | 'true' | 'false'>
  rows: Ref<AppGroup[]>
  /** 按关键字与状态过滤后的列表 */
  shownRows: ComputedRef<AppGroup[]>
  loading: Ref<boolean>
  error: Ref<string | null>
  reload: () => Promise<void>
  /** 恢复默认筛选条件（关键字 + 状态） */
  resetFilters: () => void
  canCreate: ComputedRef<boolean>
  canUpdate: ComputedRef<boolean>
  canDelete: ComputedRef<boolean>
  /** 状态开关（整体替换语义：带着原字段一起提交） */
  toggleActive: (row: AppGroup) => Promise<void>
  /** 上移 / 下移：先本地重排，再整批提交排序 */
  move: (row: AppGroup, dir: -1 | 1) => Promise<void>
  askDelete: (row: AppGroup) => Promise<void>
  formOpen: Ref<boolean>
  formTitle: ComputedRef<string>
  saving: Ref<boolean>
  formError: Ref<string | null>
  fieldErrors: Ref<Record<string, string>>
  form: GroupFormModel
  editingId: Ref<number | null>
  openCreate: () => void
  mayCloseForm: (done?: () => void) => Promise<boolean>
  openEdit: (row: AppGroup) => void
  resetForm: () => void
  submitForm: () => Promise<void>
}

export function useAppGroup(): AppGroupPageState {
  const {can} = usePermission()
  const t = i18n.global.t

  const keyword = ref('')
  const activeFilter = ref<'' | 'true' | 'false'>('')
  const rows = ref<AppGroup[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)

  const canCreate = computed(() => can('app:group:create'))
  const canUpdate = computed(() => can('app:group:update'))
  const canDelete = computed(() => can('app:group:delete'))

  const shownRows = computed(() => {
    const word = keyword.value.trim().toLowerCase()
    return rows.value.filter((g) => {
      if (activeFilter.value !== '' && String(g.is_active) !== activeFilter.value) return false
      if (!word) return true
      return g.name.toLowerCase().includes(word) || g.code.toLowerCase().includes(word)
    })
  })

  /** 恢复默认筛选条件（检索是本地过滤，搜索即重新应用，重置清空条件） */
  function resetFilters() {
    keyword.value = ''
    activeFilter.value = ''
  }

  async function reload() {
    loading.value = true
    error.value = null
    try {
      rows.value = await appApi.listGroups()
    } catch (err) {
      error.value = errorText(err)
      rows.value = []
    } finally {
      loading.value = false
    }
  }

  async function toggleActive(row: AppGroup) {
    if (!canUpdate.value) return
    try {
      const updated = await appApi.updateGroup(row.id, {
        code: row.code,
        name: row.name,
        icon: row.icon || undefined,
        description: row.description || undefined,
        sort: row.sort,
        is_active: !row.is_active,
      })
      const idx = rows.value.findIndex((g) => g.id === row.id)
      if (idx >= 0) rows.value[idx] = updated
      void toast(t('common.success'))
    } catch (err) {
      void toast(errorText(err), 'error')
    }
  }

  async function persistSort() {
    const orders = rows.value.map((g, i) => ({id: g.id, sort: (i + 1) * 10}))
    await appApi.sortGroups({orders})
    // 本地行上的 sort 同步成提交的值，界面与后端一致
    orders.forEach((o) => {
      const row = rows.value.find((g) => g.id === o.id)
      if (row) row.sort = o.sort
    })
  }

  async function move(row: AppGroup, dir: -1 | 1) {
    if (!canUpdate.value) return
    const from = rows.value.findIndex((g) => g.id === row.id)
    const to = from + dir
    if (from < 0 || to < 0 || to >= rows.value.length) return
    // 乐观重排：先换位置再提交，失败时整表重取
    const list = [...rows.value]
    const [moved] = list.splice(from, 1)
    list.splice(to, 0, moved)
    rows.value = list
    try {
      await persistSort()
      void toast(t('app.group.sortedToast'))
    } catch (err) {
      void toast(errorText(err), 'error')
      await reload()
    }
  }

  async function askDelete(row: AppGroup) {
    if (!canDelete.value || row.is_builtin) return
    const ok = await confirm({
      title: t('common.confirmDeleteTitle'),
      message: t('app.group.deleteImpact', {name: row.name}),
      confirmText: t('common.delete'),
      danger: true,
    })
    if (!ok) return
    try {
      await appApi.deleteGroup(row.id)
      void toast(t('app.group.deletedToast'))
      await reload()
    } catch (err) {
      // 组内还有应用时后端会拒绝：把原因告诉管理员
      void toast(errorText(err), 'error')
    }
  }

  /* ---------- 新增 / 编辑表单 ---------- */

  const FORM_DEFAULTS: GroupFormModel = {
    code: '',
    name: '',
    icon: '',
    description: '',
    sort: '',
    is_active: true,
  }
  const form = reactive<GroupFormModel>({...FORM_DEFAULTS})
  const formOpen = ref(false)
  const saving = ref(false)
  const formError = ref<string | null>(null)
  const fieldErrors = ref<Record<string, string>>({})
  const editingId = ref<number | null>(null)

  const formTitle = computed(() =>
    editingId.value === null ? t('app.group.create') : t('app.group.edit'),
  )

  /** 本地校验：返回字段级错误（空对象表示通过） */
  function validateForm(): Record<string, string> {
    const errors: Record<string, string> = {}
    if (!form.name.trim()) errors.name = t('app.group.errNameRequired')
    if (editingId.value === null && !form.code.trim()) errors.code = t('app.group.errCodeRequired')
    if (form.sort.trim() !== '' && !Number.isInteger(Number(form.sort)))
      errors.sort = t('app.group.errSortInvalid')
    return errors
  }

  // 点过保存后输入实时跟随：改对了红字立即消失，改错了换成新的提示
  watch(form, () => {
    if (Object.keys(fieldErrors.value).length > 0) fieldErrors.value = validateForm()
  })

  function resetForm() {
    Object.assign(form, FORM_DEFAULTS)
    editingId.value = null
    formError.value = null
    fieldErrors.value = {}
  }

  let formSnapshot = ''
  async function mayCloseForm(): Promise<boolean> {
    if (JSON.stringify(form) === formSnapshot) return true
    return confirm({
      title: t('common.unsavedTitle'),
      message: t('common.unsavedConfirm'),
      confirmText: t('common.discard'),
      cancelText: t('common.cancel'),
      danger: true,
    })
  }

  function openCreate() {
    resetForm()
    form.sort = String((rows.value.length + 1) * 10)
    formSnapshot = JSON.stringify(form)
    formOpen.value = true
  }

  function openEdit(row: AppGroup) {
    resetForm()
    editingId.value = row.id
    form.code = row.code
    form.name = row.name
    form.icon = row.icon
    form.description = row.description
    form.sort = String(row.sort)
    form.is_active = row.is_active
    formSnapshot = JSON.stringify(form)
    formOpen.value = true
  }

  async function submitForm() {
    const errors = validateForm()
    fieldErrors.value = errors
    if (Object.keys(errors).length > 0) {
      nextTick(revealFirstError) // 滚动并聚焦到第一个出错字段
      return
    }

    saving.value = true
    formError.value = null
    const sortValue = form.sort.trim() === '' ? undefined : Number(form.sort)
    try {
      if (editingId.value === null) {
        await appApi.createGroup({
          code: form.code.trim(),
          name: form.name.trim(),
          icon: form.icon.trim() || undefined,
          description: form.description.trim() || undefined,
          sort: sortValue,
          is_active: form.is_active,
        })
        void toast(t('app.group.createdToast'))
      } else {
        await appApi.updateGroup(editingId.value, {
          code: form.code.trim(),
          name: form.name.trim(),
          icon: form.icon.trim() || undefined,
          description: form.description.trim() || undefined,
          sort: sortValue,
          is_active: form.is_active,
        })
        void toast(t('common.success'))
      }
      formOpen.value = false
      await reload()
    } catch (err) {
      formError.value = errorText(err)
      const merged: Record<string, string> = {...fieldErrors.value}
      for (const [key, message] of Object.entries(toFieldErrors(err))) {
        merged[key] ??= message
      }
      fieldErrors.value = merged
    } finally {
      saving.value = false
    }
  }

  onMounted(() => {
    void reload()
  })

  return {
    keyword,
    activeFilter,
    rows,
    shownRows,
    loading,
    error,
    reload,
    resetFilters,
    canCreate,
    canUpdate,
    canDelete,
    toggleActive,
    move,
    askDelete,
    formOpen,
    formTitle,
    saving,
    formError,
    fieldErrors,
    form,
    editingId,
    openCreate,
    mayCloseForm,
    openEdit,
    resetForm,
    submitForm,
  }
}
