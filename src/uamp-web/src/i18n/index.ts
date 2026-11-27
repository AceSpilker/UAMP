// vue-i18n 实例、语言探测与切换。
// 语言包按命名空间拆成 locales/<语言>/<命名空间>.json：一个文件一个命名空间，顶层键就是命名空间名，
// 这里用 import.meta.glob 整目录读入后合并。新增命名空间 = 在两个语言目录里各加一个同名的 json，
// 不用改代码（scripts/check-i18n.mjs 会检查两种语言的键是否一致）。
import {createI18n} from 'vue-i18n'
import type {LocaleMessageDictionary} from 'vue-i18n'
import dayjs from 'dayjs'
import 'dayjs/locale/zh-cn'
import 'dayjs/locale/en'
import type {LocaleCode} from '@/types'

export type Locale = LocaleCode
export const LOCALES: Locale[] = ['zh-CN', 'en-US']
export const DEFAULT_LOCALE: Locale = 'zh-CN'
const STORAGE_KEY = 'uamp_lang'

type MessageTree = Record<string, LocaleMessageDictionary<string>>

/** 把一个语言目录下的命名空间文件合并成一棵消息树（顶层键 = 命名空间） */
function loadNamespaces(mods: Record<string, {default: unknown}>): MessageTree {
  const tree: MessageTree = {}
  for (const [path, mod] of Object.entries(mods)) {
    const file = path.slice(path.lastIndexOf('/') + 1, -'.json'.length) // 文件名 = 命名空间
    const content = mod.default as Record<string, LocaleMessageDictionary<string>>
    if (content[file] === undefined) {
      // 文件里没有与自己同名的顶层键：多半是写错了命名空间，开发时提示出来
      if (import.meta.env.DEV) console.warn(`[i18n] ${path}: missing top-level key "${file}"`)
      continue
    }
    tree[file] = content[file]
  }
  return tree
}

const zhCN = loadNamespaces(import.meta.glob('./locales/zh-CN/*.json', {eager: true}))
const enUS = loadNamespaces(import.meta.glob('./locales/en-US/*.json', {eager: true}))

export const i18n = createI18n({
  legacy: false,
  locale: DEFAULT_LOCALE,
  fallbackLocale: DEFAULT_LOCALE, // 英文缺某个键时显示中文，而不是键名
  messages: {'zh-CN': zhCN, 'en-US': enUS},
})

/** 地址栏 ?lang= 优先，其次是上次的选择，最后才是平台参数里的默认语言。 */
export function detectLocale(defaultLocale: string): Locale {
  const fromUrl = new URLSearchParams(location.search).get('lang')
  const saved = localStorage.getItem(STORAGE_KEY)
  const hit = [fromUrl, saved, defaultLocale].find((v) => v && (LOCALES as string[]).includes(v))
  return (hit as Locale) ?? DEFAULT_LOCALE
}

export const currentLocale = (): Locale => i18n.global.locale.value

/** 是否支持某种语言 */
export function isLocale(value: unknown): value is Locale {
  return typeof value === 'string' && (LOCALES as string[]).includes(value)
}

/**
 * 切换界面语言：界面文案、组件库文案、页面标题随之更新，不刷新页面。
 * persist 为 false 时只应用不记忆（启动时按地址栏或平台默认语言套用时用）。
 */
export function setLocale(locale: Locale, options: {persist?: boolean} = {}) {
  const next = isLocale(locale) ? locale : DEFAULT_LOCALE
  i18n.global.locale.value = next
  if (options.persist !== false) localStorage.setItem(STORAGE_KEY, next)
  document.documentElement.lang = next
  dayjs.locale(next === 'en-US' ? 'en' : 'zh-cn')
}
