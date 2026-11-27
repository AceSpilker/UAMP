// 回跳地址校验。验证页的 redirect 参数来自 URL，必须校验后才能使用，否则会被利用为开放重定向。

/** 只接受站内相对路径：以单个 / 开头，不能是 //、/\ 或包含反斜杠与控制字符。 */
export function safeRedirect(raw: string | null | undefined): string | null {
  if (!raw) return null
  // eslint-disable-next-line no-control-regex -- 这里就是要排除控制字符
  if (!/^\/(?![/\\])/.test(raw) || /[\\\u0000-\u001f]/.test(raw)) return null
  return raw
}

/**
 * 这个地址是不是前端自己的页面（门户、后台）。应用也有自己的站内路径（如 /data/list），
 * 那不是 vue-router 的路由：验证后要整页跳转过去，不能用 router.push。
 */
export function isSpaPath(url: string): boolean {
  const path = url.split(/[?#]/, 1)[0].replace(/\/+$/, '') || '/'
  return (
    path === '/' ||
    path === '/portal' ||
    path.startsWith('/portal/') ||
    path === '/admin' ||
    path.startsWith('/admin/')
  )
}
