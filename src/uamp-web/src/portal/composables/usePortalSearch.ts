// 门户首页的搜索关键字。PC 视图里的搜索框与手机外壳上固定的搜索栏读写的是同一个值，
// 所以放在模块级：窗口跨过断点、外壳与视图互换时关键字不丢。
import {ref, type Ref} from 'vue'

const keyword = ref('')

/** 按名称与描述过滤应用卡片（大小写不敏感） */
export function matchesKeyword(app: {name: string; description: string}, kw: string): boolean {
  const word = kw.trim().toLowerCase()
  if (!word) return true
  return app.name.toLowerCase().includes(word) || app.description.toLowerCase().includes(word)
}

export function usePortalSearch(): {keyword: Ref<string>} {
  return {keyword}
}
