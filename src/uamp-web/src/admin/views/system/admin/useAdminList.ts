// 管理员管理页的全部逻辑：分页列表、新增 / 编辑（整体替换）、启用 / 停用、重置密码。
// 管理员不提供删除（后端没有这个接口）；不能停用自己（is_self 时开关禁用）。
// 表单校验时机：点保存才校验（红字就地显示在字段下方）；红字出现后随输入实时重校验、改对了立即消失。
import {computed, nextTick, onMounted, reactive, ref, watch, type ComputedRef, type Ref} from 'vue'
import {useRoute} from 'vue-router'
import {adminApi} from '@/api/admin/admin'
import {errorText, fieldErrors} from '@/i18n/errors'
import {i18n} from '@/i18n'
import {useListPage} from '@/composables/useListPage'
import {usePermission} from '@/composables/usePermission'
import {confirm, revealFirstError, toast} from '@/ui/feedback'
import type {Admin, AdminListQuery, PageQuery, Role} from '@/types'

/** 用户名规则（与后端一致）：3–64 位，只含字母、数字与 _ . @ -（不区分大小写，后端统一转小写） */
const USERNAME_RE = /^[a-z0-9_.@-]{3,64}$/i

/** 密码规则（与后端一致）：至少 10 位，同时包含字母与数字，不含空白字符 */
export function passwordProblem(value: string): string {
  const t = i18n.global.t
  if (!value) return t('system.admin.form.passwordRequired')
  if (/\s/.test(value) || value.length < 10 || !/[A-Za-z]/.test(value) || !/\d/.test(value)) {
    return t('login.password.ruleError')
  }
  return ''
}

/** 表单字段（新增比编辑多用户名与初始密码两个字段） */
export interface AdminFormState {
  username: string
  password: string
  display_name: string
  role_ids: number[]
  email: string
  phone: string
}

const EMPTY_FORM: AdminFormState = {
  username: '',
  password: '',
  display_name: '',
  role_ids: [],
  email: '',
  phone: '',
}

export interface AdminPageState {
  query: AdminListQuery
  rows: Ref<Admin[]>
  total: Ref<number>
  loading: Ref<boolean>
  error: Ref<string | null>
  page: Ref<number>
  pageSize: Ref<number>
  load: () => Promise<void>
  search: () => Promise<void>
  reset: () => Promise<void>
  loadMore: () => Promise<void>
  refresh: () => Promise<void>
  finished: Ref<boolean>
  refreshing: Ref<boolean>
  statusOptions: {value: string; label: string}[]
  // 角色下拉（新增 / 编辑用）
  roles: Ref<Role[]>
  canCreate: ComputedRef<boolean>
  canUpdate: ComputedRef<boolean>
  canEnable: ComputedRef<boolean>
  canReset: ComputedRef<boolean>
  // 新增 / 编辑表单
  formOpen: Ref<boolean>
  saving: Ref<boolean>
  editing: Ref<Admin | null>
  form: AdminFormState
  formErrors: Ref<Record<string, string>>
  formDirty: ComputedRef<boolean>
  openCreate: () => void
  openEdit: (row: Admin) => void
  submitForm: () => Promise<void>
  // 启用 / 停用
  togglingId: Ref<number | null>
  toggleActive: (row: Admin) => Promise<void>
  // 重置密码
  resetOpen: Ref<boolean>
  resetSaving: Ref<boolean>
  resetTarget: Ref<Admin | null>
  resetPassword: Ref<string>
  resetErrors: Ref<Record<string, string>>
  openReset: (row: Admin) => Promise<void>
  mayCloseReset: (done?: () => void) => Promise<boolean>
  submitReset: () => Promise<void>
}

export function useAdminList(): AdminPageState {
  const route = useRoute()
  const {can} = usePermission()
  const t = i18n.global.t

  const list = useListPage<Admin, AdminListQuery>({
    fetcher: (q) => {
      // is_active 在地址栏里是 '1' / '0'（字符串），发给后端时换成布尔；'' = 不筛选
      const raw: unknown = (q as AdminListQuery & PageQuery).is_active
      const isActive =
        raw === '' || raw === null || raw === undefined ? undefined : raw === '1' || raw === true
      return adminApi.list({...q, is_active: isActive})
    },
    defaults: {keyword: '', is_active: ''},
    sync: true,
  })

  const roles = ref<Role[]>([])
  const togglingId = ref<number | null>(null)

  // ---------------- 新增 / 编辑 ----------------

  const formOpen = ref(false)
  const saving = ref(false)
  const editing = ref<Admin | null>(null)
  const form = reactive<AdminFormState>({...EMPTY_FORM})
  const formErrors = ref<Record<string, string>>({})
  const formSnapshot = ref('')

  const formDirty = computed(() => JSON.stringify(form) !== formSnapshot.value)

  function fillForm(row: Admin | null) {
    editing.value = row
    form.username = row?.username ?? ''
    form.password = ''
    form.display_name = row?.display_name ?? ''
    form.role_ids = (row?.roles ?? []).map((role) => role.id)
    form.email = row?.email ?? ''
    form.phone = row?.phone ?? ''
    formErrors.value = {}
    formSnapshot.value = JSON.stringify(form)
  }

  function openCreate() {
    fillForm(null)
    formOpen.value = true
  }

  function openEdit(row: Admin) {
    fillForm(row)
    formOpen.value = true
  }

  /** 前端先做一轮与后端一致的本地校验，返回错误对象（空对象表示通过） */
  function validateForm(): Record<string, string> {
    const errors: Record<string, string> = {}
    if (!editing.value) {
      if (!form.username.trim()) errors.username = t('system.admin.form.usernameRequired')
      else if (!USERNAME_RE.test(form.username.trim())) {
        errors.username = t('system.admin.form.usernameRule')
      }
      const pwdProblem = passwordProblem(form.password)
      if (pwdProblem) errors.password = pwdProblem
    }
    if (!form.display_name.trim()) errors.display_name = t('system.admin.form.displayNameRequired')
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
    try {
      if (editing.value) {
        // 编辑是整体替换：显示名、角色、联系方式（用户名与密码不在编辑范围）
        await adminApi.update(editing.value.id, {
          display_name: form.display_name.trim(),
          role_ids: [...new Set(form.role_ids)],
          email: form.email.trim(),
          phone: form.phone.trim(),
        })
        toast(t('system.admin.editDone'))
      } else {
        await adminApi.create({
          username: form.username.trim(),
          password: form.password,
          display_name: form.display_name.trim(),
          role_ids: [...new Set(form.role_ids)],
          email: form.email.trim(),
          phone: form.phone.trim(),
        })
        toast(t('system.admin.createDone'))
      }
      formOpen.value = false
      await list.load()
    } catch (err) {
      const errors = fieldErrors(err)
      if (Object.keys(errors).length > 0) formErrors.value = errors
      toast(errorText(err), 'error')
    } finally {
      saving.value = false
    }
  }

  // ---------------- 启用 / 停用 ----------------

  async function toggleActive(row: Admin) {
    if (row.is_self || togglingId.value !== null) return
    togglingId.value = row.id
    try {
      if (row.is_active) {
        await adminApi.disable(row.id)
        toast(t('system.admin.disableDone', {name: row.display_name || row.username}))
      } else {
        await adminApi.enable(row.id)
        toast(t('system.admin.enableDone', {name: row.display_name || row.username}))
      }
      await list.load()
    } catch (err) {
      toast(errorText(err), 'error')
    } finally {
      togglingId.value = null
    }
  }

  // ---------------- 重置密码 ----------------

  const resetOpen = ref(false)
  const resetSaving = ref(false)
  const resetTarget = ref<Admin | null>(null)
  const resetPassword = ref('')
  const resetErrors = ref<Record<string, string>>({})

  /** 先危险操作确认（写明影响范围），确认后才弹输入新密码的小弹层 */
  let resetSnapshot = ''
  async function mayCloseReset(): Promise<boolean> {
    if (JSON.stringify({new_password: resetPassword.value}) === resetSnapshot) return true
    return confirm({
      title: t('common.unsavedTitle'),
      message: t('common.unsavedConfirm'),
      confirmText: t('common.discard'),
      cancelText: t('common.cancel'),
      danger: true,
    })
  }

  async function openReset(row: Admin) {
    const ok = await confirm({
      title: t('system.admin.resetConfirmTitle'),
      message: t('system.admin.resetConfirm', {name: row.display_name || row.username}),
      danger: true,
    })
    if (!ok) return
    resetTarget.value = row
    resetPassword.value = ''
    resetErrors.value = {}
    resetSnapshot = JSON.stringify({new_password: resetPassword.value})
    resetOpen.value = true
  }

  async function submitReset() {
    const target = resetTarget.value
    if (!target) return
    const problem = passwordProblem(resetPassword.value)
    if (problem) {
      resetErrors.value = {new_password: problem}
      nextTick(revealFirstError)
      return
    }
    resetSaving.value = true
    resetErrors.value = {}
    try {
      await adminApi.resetPassword(target.id, {new_password: resetPassword.value})
      toast(t('system.admin.resetDone'))
      resetOpen.value = false
    } catch (err) {
      const errors = fieldErrors(err)
      if (Object.keys(errors).length > 0) resetErrors.value = errors
      toast(errorText(err), 'error')
    } finally {
      resetSaving.value = false
    }
  }

  // 点过保存后输入实时跟随：改对了红字立即消失
  watch(resetPassword, () => {
    if (resetOpen.value && !resetSaving.value && Object.keys(resetErrors.value).length > 0) {
      resetErrors.value = {}
    }
  })

  const statusOptions = [
    {value: '', label: t('system.admin.statusAll')},
    {value: '1', label: t('common.status.active.enabled')},
    {value: '0', label: t('common.status.active.disabled')},
  ]

  onMounted(() => {
    // 角色下拉：一次取全（不分页）
    adminApi
      .listRoles()
      .then((data) => {
        roles.value = data
      })
      .catch(() => {
        // 角色加载失败不阻塞列表：表单里的角色下拉为空，保存时会拿到后端的字段级错误
      })
    // 工作台快捷入口带 ?create=1：直接打开新增表单
    if (route.query.create === '1' && can('system:admin:create')) openCreate()
    void list.load()
  })

  return {
    query: list.query,
    rows: list.rows,
    total: list.total,
    loading: list.loading,
    error: list.error,
    page: list.page,
    pageSize: list.pageSize,
    load: list.load,
    search: list.search,
    reset: list.reset,
    loadMore: list.loadMore,
    refresh: list.refresh,
    finished: list.finished,
    refreshing: list.refreshing,
    statusOptions,
    roles,
    canCreate: computed(() => can('system:admin:create')),
    canUpdate: computed(() => can('system:admin:update')),
    canEnable: computed(() => can('system:admin:enable')),
    canReset: computed(() => can('system:admin:reset-password')),
    formOpen,
    saving,
    editing,
    form,
    formErrors,
    formDirty,
    openCreate,
    openEdit,
    submitForm,
    togglingId,
    toggleActive,
    resetOpen,
    resetSaving,
    resetTarget,
    resetPassword,
    resetErrors,
    openReset,
    mayCloseReset,
    submitReset,
  }
}
