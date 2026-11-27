// 门户用的授权码工具。规则只有一份，放在公共的 utils/authCode.ts 里，这里转出来，
// 门户模块内的代码统一从 @/portal/utils/authCode 引用。
export {
  AUTH_CODE_BODY_LENGTH,
  AUTH_CODE_GROUP_SIZE,
  formatAuthCode,
  groupAuthCode,
  normalizeAuthCode,
} from '@/utils/authCode'
import {AUTH_CODE_BODY_LENGTH, normalizeAuthCode} from '@/utils/authCode'

const STORAGE_KEY = 'uamp:auth-code'

/**
 * 本标签页里验证成功的授权码：会话面板用它显示掩码（ABCD-****）。
 * 后端出于安全不回传授权码，只能记住用户自己输入的那一次；标签页关闭即消失，退出登录时清除。
 */
export function rememberAuthCode(code: string) {
  const normalized = normalizeAuthCode(code)
  if (normalized) sessionStorage.setItem(STORAGE_KEY, normalized)
}

export function forgetAuthCode() {
  sessionStorage.removeItem(STORAGE_KEY)
}

/** 授权码掩码（ABCD-****）：取正文前 4 位，其余打码；没有记住授权码时返回空串 */
export function rememberedAuthCodeMask(): string {
  const normalized = normalizeAuthCode(sessionStorage.getItem(STORAGE_KEY))
  if (!normalized) return ''
  // 系统生成的授权码带前缀（UAMP…），掩码取正文部分；自定义授权码整体处理
  const body =
    normalized.length > AUTH_CODE_BODY_LENGTH
      ? normalized.slice(-AUTH_CODE_BODY_LENGTH)
      : normalized
  return `${body.slice(0, 4)}-****`
}
