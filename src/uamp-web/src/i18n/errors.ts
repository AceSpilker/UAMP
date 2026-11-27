// 业务错误码 → 界面文案。
// 后端返回的 message 是中文，只作兜底：常见错误码与跳转原因码在语言包 errors 里有对应文案，这里按错误码取。
import type {BizError} from '@/api/http'
import {i18n} from '@/i18n'
import type {FieldError} from '@/types'

/** 业务错误码 → 语言包键。新增错误码时在这里登记，并在 zh-CN / en-US 的 errors.json 里各加一条 */
export const ERROR_KEYS: Readonly<Record<number, string>> = {
  10001: 'errors.10001',
  10002: 'errors.10002',
  10003: 'errors.10003',
  10004: 'errors.10004',
  10005: 'errors.10005',
  10006: 'errors.10006',
  20001: 'errors.20001',
  20002: 'errors.20002',
  20003: 'errors.20003',
  20004: 'errors.20004',
  20005: 'errors.20005',
  20006: 'errors.20006',
  20007: 'errors.20007',
  20008: 'errors.20008',
  20009: 'errors.20009',
  20010: 'errors.20010',
  20011: 'errors.20011',
  20012: 'errors.20012',
  20013: 'errors.20013',
  20014: 'errors.20014',
  20015: 'errors.20015',
  20016: 'errors.20016',
  30001: 'errors.30001',
  30002: 'errors.30002',
  30003: 'errors.30003',
  30004: 'errors.30004',
  30005: 'errors.30005',
  30006: 'errors.30006',
  30007: 'errors.30007',
  30008: 'errors.30008',
  30009: 'errors.30009',
  30010: 'errors.30010',
  30011: 'errors.30011',
  30012: 'errors.30012',
  40001: 'errors.40001',
  40002: 'errors.40002',
  40003: 'errors.40003',
  40004: 'errors.40004',
  40005: 'errors.40005',
  40006: 'errors.40006',
  40007: 'errors.40007',
}

/** 按结构判断是不是业务错误（BizError，或被序列化过的同形对象），这里只用到类型，不引入请求层 */
function toBizError(err: unknown): BizError | null {
  if (typeof err !== 'object' || err === null) return null
  const candidate = err as {code?: unknown; message?: unknown; data?: unknown}
  return typeof candidate.code === 'number' && typeof candidate.message === 'string'
    ? (candidate as BizError)
    : null
}

/** 某个业务错误码的文案：语言包里有就用它，没有就显示错误码本身 */
export function errorTextOf(code: number): string {
  const key = ERROR_KEYS[code]
  return key && i18n.global.te(key) ? i18n.global.t(key) : String(code)
}

/**
 * 错误的界面文案。
 * 已登记的错误码取语言包里的文案；其余取后端 message（中文兜底）；两者都没有时给一句通用提示。
 */
export function errorText(err: unknown): string {
  const biz = toBizError(err)
  if (biz) {
    const key = ERROR_KEYS[biz.code]
    if (key && i18n.global.te(key)) return i18n.global.t(key)
    if (biz.message) return biz.message
    return i18n.global.t('common.requestFailed')
  }
  if (typeof err === 'string' && err.trim()) return err
  if (err instanceof Error && err.message) return err.message
  return i18n.global.t('common.requestFailed')
}

/** 后端附带的附加说明（data.detail），例如剩余尝试次数、自定义授权码不合规的具体原因；没有则返回空串 */
export function errorDetail(err: unknown): string {
  const data = toBizError(err)?.data as {detail?: unknown} | undefined
  return typeof data?.detail === 'string' ? data.detail : ''
}

/** 参数错误（10001）时的字段级错误：{ 字段路径: 提示 }，供表单内联展示；没有则返回空对象 */
export function fieldErrors(err: unknown): Record<string, string> {
  const errors = (toBizError(err)?.data as {errors?: unknown} | undefined)?.errors
  if (!Array.isArray(errors)) return {}
  const out: Record<string, string> = {}
  for (const item of errors as FieldError[]) {
    if (item && typeof item.field === 'string' && typeof item.message === 'string') {
      // 同一个字段有多条时保留第一条
      out[item.field] ??= item.message
    }
  }
  return out
}
