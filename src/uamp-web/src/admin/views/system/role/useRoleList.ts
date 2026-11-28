// 角色权限页的全部逻辑：角色列表（不分页，支持名称 / 编码关键字检索）、权限点目录、新增 / 编辑（含权限点树）、复制与删除。
// 内置的超级管理员角色不可修改；内置角色不可删除；仍有管理员使用的角色删除会被后端拒绝（展示原因）。
// 表单校验时机：点保存才校验（红字就地显示在字段下方）；红字出现后随输入实时重校验、改对了立即消失。
import {computed, nextTick, onMounted, reactive, ref, watch, type ComputedRef, type Ref} from 'vue'
import {adminApi} from '@/api/admin/admin'
import {errorDetail, errorText, fieldErrors} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {usePermission} from '@/composables/usePermission'
import {confirm, revealFirstError, toast} from '@/ui/feedback'
import type {PermissionCatalog, Role} from '@/types'

/** 内置的超级管理员角色：不可修改、不可删除（权限由 is_superuser 标记决定，不看权限点） */
const SUPER_ADMIN_CODE = 'SUPER_ADMIN'

export interface RoleFormState {
  code: string
  name: string
  description: string
  sort: number
  permissions: string[]
}

const EMPTY_FORM: RoleFormState = {code: '', name: '', description: '', sort: 0, permissions: []}

export interface RolePageState {
  roles: ComputedRef<Role[]>
  /** 检索关键字（角色名称 / 编码，前端过滤） */
  keyword: Ref<string>
  loading: Ref<boolean>
  refreshing: Ref<boolean>
  error: Ref<string | null>
  hasData: Ref<boolean>
  load: () => Promise<void>
  refresh: () => Promise<void>
  search: () => void
  reset: () => void
  canCreate: ComputedRef<boolean>
  canUpdate: ComputedRef<boolean>
  canDelete: ComputedRef<boolean>
  /** 内置的超级管理员角色不能编辑 */
  isProtected: (role: Role) => boolean
  // 权限点目录
  catalog: Ref<PermissionCatalog | null>
  /** 权限点文案：语言包里有对应键就用它，否则退回后端返回的 label */
  permLabel: (code: string, fallback: string) => string
  // 新增 / 编辑表单
  formOpen: Ref<boolean>
  saving: Ref<boolean>
  editing: Ref<Role | null>
  form: RoleFormState
  formErrors: Ref<Record<string, string>>
  formDirty: ComputedRef<boolean>
  openCreate: () => void
  openEdit: (role: Role) => void
  /** 复制角色：预填新建表单（编码留空） */
  copyRole: (role: Role) => void
  submitForm: () => Promise<void>
  // 删除
  remove: (role: Role) => Promise<void>
}

const CODE_RE = /^[A-Z][A-Z0-9_]{1,63}$/

export function useRoleList(): RolePageState {
  const {can} = usePermission()
  const {t, te} = i18n.global

  const allRoles = ref<Role[]>([])
  const loading = ref(false)
  const refreshing = ref(false)
  const error = ref<string | null>(null)
  const loaded = ref(false)
  const catalog = ref<PermissionCatalog | null>(null)

  // 检索：角色列表一次取全（不分页），关键字在前端按名称 / 编码过滤
  const keyword = ref('')
  const applied = ref('')
  const roles = computed<Role[]>(() => {
    const kw = applied.value.trim().toLowerCase()
    if (!kw) return allRoles.value
    return allRoles.value.filter(
      (role) => role.name.toLowerCase().includes(kw) || role.code.toLowerCase().includes(kw),
    )
  })

  function search() {
    applied.value = keyword.value
  }

  function reset() {
    keyword.value = ''
    applied.value = ''
  }

  async function load() {
    if (loading.value) return
    loading.value = true
    error.value = null
    try {
      allRoles.value = await adminApi.listRoles()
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

  function loadCatalog() {
    if (catalog.value) return
    adminApi
      .permissionCatalog()
      .then((data) => {
        catalog.value = data
      })
      .catch(() => {
        // 目录加载失败：树显示空态，后端 label 兜底
      })
  }

  /** 权限点文案：优先取语言包（system.role.permission.<code>），没有就用后端返回的中文 label */
  function permLabel(code: string, fallback: string): string {
    const key = `system.role.permission.${code}`
    return te(key) ? t(key) : fallback
  }

  function isProtected(role: Role): boolean {
    return role.code === SUPER_ADMIN_CODE
  }

  // ---------------- 新增 / 编辑 ----------------

  const formOpen = ref(false)
  const saving = ref(false)
  const editing = ref<Role | null>(null)
  const form = reactive<RoleFormState>({...EMPTY_FORM, permissions: []})
  const formErrors = ref<Record<string, string>>({})
  const formSnapshot = ref('')

  const formDirty = computed(() => JSON.stringify(form) !== formSnapshot.value)

  function fillForm(role: Role | null) {
    editing.value = role
    form.code = role?.code ?? ''
    form.name = role?.name ?? ''
    form.description = role?.description ?? ''
    form.sort = role?.sort ?? 0
    form.permissions = [...(role?.permissions ?? [])]
    formErrors.value = {}
    formSnapshot.value = JSON.stringify(form)
    loadCatalog()
  }

  function openCreate() {
    fillForm(null)
    formOpen.value = true
  }

  function openEdit(role: Role) {
    fillForm(role)
    formOpen.value = true
  }

  /** 复制角色：预填新建表单；编码必须新填（编码唯一，创建后不可修改） */
  function copyRole(role: Role) {
    editing.value = null
    form.code = ''
    form.name = role.name
    form.description = role.description ?? ''
    form.sort = role.sort
    form.permissions = [...role.permissions]
    formErrors.value = {}
    formSnapshot.value = JSON.stringify(form)
    loadCatalog()
    formOpen.value = true
  }

  function validateForm(): Record<string, string> {
    const errors: Record<string, string> = {}
    if (!form.name.trim()) errors.name = t('system.role.form.nameRequired')
    if (!editing.value) {
      if (!form.code.trim()) errors.code = t('system.role.form.codeRequired')
      else if (!CODE_RE.test(form.code.trim().toUpperCase())) {
        errors.code = t('system.role.form.codeRule')
      }
    }
    return errors
  }

  // 点过保存后输入实时跟随：改对了红字立即消失，改错了换成新的提示
  watch(form, () => {
    if (Object.keys(formErrors.value).length > 0 && !saving.value) formErrors.value = validateForm()
  })

  async function submitForm() {
    const problems = validateForm()
    if (Object.keys(problems).length > 0) {
      formErrors.value = problems
      nextTick(revealFirstError) // 滚动并聚焦到第一个出错字段
      return
    }
    saving.value = true
    formErrors.value = {}
    const payload = {
      name: form.name.trim(),
      description: form.description.trim(),
      permissions: [...form.permissions],
      sort: form.sort,
    }
    try {
      if (editing.value) {
        // 编辑不带新编码（创建后不可修改）：带原编码只为满足入参类型，后端编辑接口会忽略它
        await adminApi.updateRole(editing.value.id, {
          ...payload,
          code: editing.value.code,
        })
        toast(t('system.role.editDone'))
      } else {
        await adminApi.createRole({...payload, code: form.code.trim().toUpperCase()})
        toast(t('system.role.createDone'))
      }
      formOpen.value = false
      await load()
    } catch (err) {
      const errors = fieldErrors(err)
      if (Object.keys(errors).length > 0) formErrors.value = errors
      toast(errorText(err), 'error')
    } finally {
      saving.value = false
    }
  }

  // ---------------- 删除 ----------------

  async function remove(role: Role) {
    const count = role.admin_count
    const ok = await confirm({
      title: t('system.role.deleteTitle'),
      message: t('system.role.deleteConfirm', {name: role.name}),
      danger: true,
    })
    if (!ok) return
    try {
      await adminApi.deleteRole(role.id)
      toast(t('system.role.deleteDone'))
      await load()
    } catch (err) {
      // 仍有管理员使用时后端拒绝并给出原因（data.detail）：优先展示它
      const detail = errorDetail(err)
      toast(detail || errorText(err), 'error')
      if (count > 0) await load()
    }
  }

  onMounted(() => {
    void load()
  })

  return {
    roles,
    keyword,
    loading,
    refreshing,
    error,
    hasData: computed(() => loaded.value),
    load,
    refresh,
    search,
    reset,
    canCreate: computed(() => can('system:role:create')),
    canUpdate: computed(() => can('system:role:update')),
    canDelete: computed(() => can('system:role:delete')),
    isProtected,
    catalog,
    permLabel,
    formOpen,
    saving,
    editing,
    form,
    formErrors,
    formDirty,
    openCreate,
    openEdit,
    copyRole,
    submitForm,
    remove,
  }
}
