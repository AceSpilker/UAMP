// 授权码的规范化与展示。规则与服务端一致（见授权验证与权限控制）。

/** 系统生成的授权码：正文 20 位，展示时按 5 位一组 */
export const AUTH_CODE_BODY_LENGTH = 20
export const AUTH_CODE_GROUP_SIZE = 5

/** 规范化：转大写，去掉空格、连字符与下划线。验证、分组展示都用这个形式 */
export function normalizeAuthCode(raw: unknown): string {
  return String(raw ?? '')
    .replace(/[\s\-_]/g, '')
    .toUpperCase()
}

/** 输入框里的分组显示：每 5 位插入一个连字符（从左往右，前缀与正文不区分） */
export function groupAuthCode(code: string, size = AUTH_CODE_GROUP_SIZE): string {
  return code.replace(new RegExp(`(.{${size}})(?=.+)`, 'g'), '$1-')
}

/**
 * 结果弹窗里的展示：系统生成的授权码保留前缀、正文按 5 位一组加连字符（UAMP-ABCDE-FGHIJ-KLMNP）；
 * 自定义授权码原样显示。按授权码的 kind 判断，不用正则猜：21–28 位的自定义授权码长得和系统生成的一样。
 */
export function formatAuthCode(code: string, kind: 'generated' | 'custom'): string {
  const normalized = normalizeAuthCode(code)
  if (kind !== 'generated' || normalized.length <= AUTH_CODE_BODY_LENGTH) return normalized
  const head = normalized.slice(0, -AUTH_CODE_BODY_LENGTH)
  const body = normalized.slice(-AUTH_CODE_BODY_LENGTH)
  return `${head}-${body.replace(/(.{5})(?=.+)/g, '$1-')}`
}
