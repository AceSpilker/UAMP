// 浏览器端下载：请求层拿到文件流后交给这里保存。

/**
 * 从 Content-Disposition 里取文件名。
 * 优先 RFC 5987 的 filename*（UTF-8 百分号编码，能正确还原中文名），其次普通 filename；都没有时返回 null。
 */
export function filenameFromDisposition(header: string | null | undefined): string | null {
  if (!header) return null
  const encoded = /filename\*\s*=\s*(?:[\w-]+)?'[^']*'([^;]+)/i.exec(header)
  if (encoded) {
    try {
      const name = decodeURIComponent(encoded[1].trim())
      if (name) return stripQuotes(name)
    } catch {
      // 编码不合法：退回到普通 filename
    }
  }
  const plain = /filename\s*=\s*(?:"([^"]*)"|'([^']*)'|([^;]+))/i.exec(header)
  const name = plain?.[1] ?? plain?.[2] ?? plain?.[3]
  return name ? stripQuotes(name.trim()) : null
}

function stripQuotes(name: string): string {
  // 去掉路径部分：后端给的文件名里不应该带目录，带上也不采用
  return (
    name
      .replace(/^["']|["']$/g, '')
      .split(/[\\/]/)
      .pop() ?? name
  )
}

/** 把文件流保存成文件：生成临时地址，用一个隐藏的链接触发下载，随后释放 */
export function saveBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.rel = 'noopener'
  link.style.display = 'none'
  document.body.append(link)
  link.click()
  link.remove()
  // 过一会儿再释放：部分浏览器在 click 之后才真正开始读取这个地址
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

/** 导出接口的通用默认名：后端没给文件名时用 */
export function exportFilename(prefix: string, extension = 'csv'): string {
  const now = new Date()
  const pad = (n: number) => String(n).padStart(2, '0')
  const stamp = `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}`
  return `${prefix}-${stamp}.${extension}`
}
