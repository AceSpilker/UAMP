// 修改密码的表单逻辑：本地校验、提交、接口错误回填到字段上。PC 的对话框与手机的底部弹层共用这一份。
import {computed, reactive, ref} from 'vue'
import type {ComputedRef, Ref} from 'vue'
import {authApi} from '@/api/admin/auth'
import {errorText, fieldErrors} from '@/i18n/errors'
import {toast} from '@/ui/feedback'
import {i18n} from '@/i18n'

/** 新密码的规则：至少 10 位，且同时包含字母与数字（与服务端一致） */
const PASSWORD_RE = /^(?=.*[A-Za-z])(?=.*\d).{10,}$/

export interface ChangePasswordForm {
  old_password: string
  new_password: string
  confirm_password: string
}

export type PasswordField = keyof ChangePasswordForm
export type PasswordErrors = Record<PasswordField, string>

export interface ChangePasswordState {
  /** 弹层是否打开 */
  open: Ref<boolean>
  saving: Ref<boolean>
  form: ChangePasswordForm
  /** 字段级错误 */
  errors: PasswordErrors
  /** 不属于某个字段的错误（网络、服务端） */
  error: Ref<string | null>
  /** 三个框都填了才能提交 */
  canSubmit: ComputedRef<boolean>
  /** 打开弹层：表单重置为空 */
  show: () => void
  close: () => void
  /** 校验并提交；成功返回 true 并关闭弹层 */
  submit: () => Promise<boolean>
}

const EMPTY: ChangePasswordForm = {old_password: '', new_password: '', confirm_password: ''}

export function useChangePassword(): ChangePasswordState {
  const t = i18n.global.t
  const isOpen = ref(false)
  const saving = ref(false)
  const form = reactive<ChangePasswordForm>({...EMPTY})
  const errors = reactive<PasswordErrors>({
    old_password: '',
    new_password: '',
    confirm_password: '',
  })
  const error = ref<string | null>(null)

  const canSubmit = computed(
    () => form.old_password !== '' && form.new_password !== '' && form.confirm_password !== '',
  )

  function reset() {
    Object.assign(form, EMPTY)
    Object.assign(errors, {old_password: '', new_password: '', confirm_password: ''})
    error.value = null
  }

  function show() {
    reset()
    isOpen.value = true
  }

  function close() {
    if (saving.value) return // 提交中不让关：等接口返回再关，避免用户以为没提交
    isOpen.value = false
  }

  /** 本地校验；返回是否通过 */
  function validate(): boolean {
    Object.assign(errors, {old_password: '', new_password: '', confirm_password: ''})
    error.value = null
    if (!form.old_password) errors.old_password = t('login.password.oldRequired')
    if (!PASSWORD_RE.test(form.new_password)) errors.new_password = t('login.password.ruleError')
    if (form.confirm_password !== form.new_password)
      errors.confirm_password = t('login.password.mismatch')
    return !errors.old_password && !errors.new_password && !errors.confirm_password
  }

  async function submit(): Promise<boolean> {
    if (saving.value || !validate()) return false
    saving.value = true
    try {
      await authApi.changePassword({
        old_password: form.old_password,
        new_password: form.new_password,
      })
      void toast(t('login.password.success'), 'success')
      isOpen.value = false
      reset()
      return true
    } catch (err) {
      // 40005（原密码错误）与参数错误落到对应的字段上，其余显示在表单下方
      const code = (err as {code?: unknown}).code
      if (code === 40005) errors.old_password = errorText(err)
      else {
        const fields = fieldErrors(err)
        if (Object.keys(fields).length > 0) Object.assign(errors, fields)
        else error.value = errorText(err)
      }
      return false
    } finally {
      saving.value = false
    }
  }

  return {open: isOpen, saving, form, errors, error, canSubmit, show, close, submit}
}
