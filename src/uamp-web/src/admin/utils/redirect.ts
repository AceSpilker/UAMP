// 后台的回跳地址校验。登录页的 redirect 参数来自 URL，只能指向后台自己的页面。

/** 只接受 /admin/ 下的站内路径：以 /admin 开头且后面是 /、?、# 或结尾，不能有反斜杠与控制字符 */
export function safeAdminPath(raw: string | null | undefined): string | null {
  if (!raw) return null
  // eslint-disable-next-line no-control-regex -- 这里就是要排除控制字符
  if (!/^\/admin(?:[/?#]|$)/.test(raw) || /[\\\u0000-\u001f]/.test(raw)) return null
  return raw
}

/** 登录后要回去的地址：后台页面，但不是登录页自己（否则会原地打转） */
export function safeAdminRedirect(raw: string | null | undefined): string | null {
  const value = safeAdminPath(raw)
  if (!value) return null
  return /^\/admin\/login(?:[/?#]|$)/.test(value) ? null : value
}
