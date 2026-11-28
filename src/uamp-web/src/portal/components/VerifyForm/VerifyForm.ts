// 授权验证表单的逻辑：输入时规范化并分组显示、提交、就地显示失败原因。PC 与手机两份视图都从这里取状态。
import {computed, ref, type ComputedRef, type Ref} from 'vue'
import {portalApi} from '@/api/portal'
import {i18n} from '@/i18n'
import {errorDetail, errorText} from '@/i18n/errors'
import {groupAuthCode, normalizeAuthCode} from '@/utils/authCode'
import {rememberAuthCode} from '@/portal/utils/authCode'
import type {PortalVerifyResult} from '@/types'

export interface VerifyFormState {
  /** 输入框里的值：已经转成大写、按 5 位一组用连字符分开 */
  code: Ref<string>
  submitting: Ref<boolean>
  /** 失败原因（按错误码取语言包里的文案：不存在 / 已禁用 / 已过期 / 尚未生效 / 达到上限 / 频率过快） */
  error: Ref<string | null>
  /** 接口附加的说明（有则在失败原因下面再显示一行） */
  detail: Ref<string | null>
  canSubmit: ComputedRef<boolean>
  /** 输入框的值变了：转大写，去掉空格，再按 5 位一组插入连字符 */
  onInput: (value: string) => void
  /** 提交验证；成功时返回接口结果，失败时返回 null（失败原因已经写进 error） */
  submit: () => Promise<PortalVerifyResult | null>
}

/** 输入时把用户输入的内容规范化并分组：粘贴带空格或横线的内容也能识别 */
export function formatCodeInput(raw: string): string {
  return groupAuthCode(normalizeAuthCode(raw))
}

export function useVerifyForm(redirect: () => string | null): VerifyFormState {
  const t = i18n.global.t
  const code = ref('')
  const submitting = ref(false)
  const error = ref<string | null>(null)
  const detail = ref<string | null>(null)

  const canSubmit = computed(() => normalizeAuthCode(code.value).length > 0)

  function onInput(value: string) {
    code.value = formatCodeInput(value)
    if (error.value === t('portal.verify.emptyCode')) error.value = null // 一旦开始输入就撤掉"不能为空"的提示
  }

  async function submit(): Promise<PortalVerifyResult | null> {
    const normalized = normalizeAuthCode(code.value)
    // 提交期间按钮置灰并显示加载，这里再挡一次，防止回车连按造成重复提交
    if (submitting.value) return null
    error.value = null
    detail.value = null
    if (!normalized) {
      // 按钮不再因空输入禁用：点击/回车时给出就地提示，而不是毫无反应
      error.value = t('portal.verify.emptyCode')
      return null
    }
    submitting.value = true
    try {
      const result = await portalApi.verify(normalized, redirect())
      // 记住本次输入的授权码：会话面板显示掩码用（后端不回传授权码）
      rememberAuthCode(normalized)
      return result
    } catch (err) {
      error.value = errorText(err)
      detail.value = errorDetail(err)
      return null
    } finally {
      submitting.value = false
    }
  }

  return {code, submitting, error, detail, canSubmit, onInput, submit}
}
