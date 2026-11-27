// 国际化：语言探测、错误码文案、两种语言包的键一致性
import {readdirSync, readFileSync} from 'node:fs'
import {join} from 'node:path'
import {afterEach, beforeEach, describe, expect, it} from 'vitest'
import {BizError} from '@/api/http'
import {errorText, errorTextOf, fieldErrors} from '@/i18n/errors'
import {DEFAULT_LOCALE, detectLocale, i18n, setLocale} from '@/i18n'

const LOCALES = join(process.cwd(), 'src/i18n/locales')

describe('detectLocale', () => {
  beforeEach(() => {
    localStorage.clear()
    history.replaceState(null, '', '/')
  })

  it('都没有时取平台默认语言', () => {
    expect(detectLocale('en-US')).toBe('en-US')
    expect(detectLocale('zh-CN')).toBe('zh-CN')
  })

  it('上次的选择优先于平台默认语言', () => {
    localStorage.setItem('uamp_lang', 'en-US')
    expect(detectLocale('zh-CN')).toBe('en-US')
  })

  it('地址栏 ?lang= 最优先', () => {
    localStorage.setItem('uamp_lang', 'en-US')
    history.replaceState(null, '', '/?lang=zh-CN')
    expect(detectLocale('en-US')).toBe('zh-CN')
  })

  it('不认识的值一律忽略，兜底回到默认语言', () => {
    localStorage.setItem('uamp_lang', 'fr-FR')
    history.replaceState(null, '', '/?lang=xx')
    expect(detectLocale('de')).toBe(DEFAULT_LOCALE)
  })
})

describe('errorText', () => {
  afterEach(() => {
    setLocale('zh-CN', {persist: false})
  })

  it('已登记的错误码取语言包里的文案，随界面语言变化', () => {
    setLocale('zh-CN', {persist: false})
    expect(errorText(new BizError(20003, '接口里的中文兜底'))).toBe('授权码已过期，请联系管理员')
    setLocale('en-US', {persist: false})
    expect(errorText(new BizError(20003, '接口里的中文兜底'))).toBe(errorTextOf(20003))
    expect(errorTextOf(20003)).not.toMatch(/[\u3400-\u9fff]/) // 不再是中文
  })

  it('未登记的错误码退回接口返回的 message', () => {
    expect(errorText(new BizError(99999, '接口里的说明'))).toBe('接口里的说明')
  })

  it('不是业务错误时用 Error 的 message；什么都没有时用通用提示', () => {
    expect(errorText(new Error('boom'))).toBe('boom')
    expect(errorText('plain')).toBe('plain')
    expect(errorText(undefined)).toBe(i18n.global.t('common.requestFailed'))
  })

  it('参数错误（10001）按字段整理成 { 字段: 提示 }', () => {
    const err = new BizError(10001, '参数错误', {
      errors: [
        {field: 'access_path', message: '访问路径为平台保留路径'},
        {field: 'target_host', message: '必填'},
      ],
    })
    expect(fieldErrors(err)).toEqual({access_path: '访问路径为平台保留路径', target_host: '必填'})
    expect(fieldErrors(new BizError(20003, 'x'))).toEqual({})
    expect(fieldErrors(undefined)).toEqual({})
  })
})

/** 把嵌套对象摊平成 { 'a.b.c': '文案' } */
function flatten(
  obj: Record<string, unknown>,
  prefix = '',
  out: Record<string, string> = {},
): Record<string, string> {
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (value !== null && typeof value === 'object' && !Array.isArray(value)) {
      flatten(value as Record<string, unknown>, path, out)
    } else {
      out[path] = String(value)
    }
  }
  return out
}

const placeholders = (message: string) =>
  [...new Set([...message.matchAll(/\{(\w+)\}/g)].map((m) => m[1]))].sort()
const pluralForms = (message: string) => message.replace(/\{'[^']*'\}/g, '').split('|').length

describe('语言包', () => {
  const files = readdirSync(join(LOCALES, 'zh-CN'))
    .filter((f) => f.endsWith('.json'))
    .sort()
  const read = (lang: string, file: string) =>
    JSON.parse(readFileSync(join(LOCALES, lang, file), 'utf8')) as Record<
      string,
      Record<string, unknown>
    >

  it('两种语言的命名空间文件一一对应', () => {
    const en = readdirSync(join(LOCALES, 'en-US'))
      .filter((f) => f.endsWith('.json'))
      .sort()
    expect(en).toEqual(files)
    expect(files.length).toBeGreaterThan(0)
  })

  it('每个文件只有一个顶层键，且等于文件名（命名空间）', () => {
    for (const file of files) {
      const ns = file.replace(/\.json$/, '')
      for (const lang of ['zh-CN', 'en-US']) {
        expect(Object.keys(read(lang, file))).toEqual([ns])
      }
    }
  })

  it.each(files)('%s：两种语言的键、占位符与复数写法完全一致', (file) => {
    const zh = flatten(read('zh-CN', file))
    const en = flatten(read('en-US', file))
    expect(Object.keys(en).sort()).toEqual(Object.keys(zh).sort())
    for (const key of Object.keys(zh)) {
      expect(placeholders(en[key] ?? ''), `${file}:${key}`).toEqual(placeholders(zh[key] ?? ''))
      expect(pluralForms(en[key] ?? ''), `${file}:${key}`).toBe(pluralForms(zh[key] ?? ''))
    }
  })

  it('已登记的错误码在语言包里都有文案', () => {
    const codes = [
      10001,
      10002,
      10003,
      10004,
      10005,
      10006,
      ...Array.from({length: 16}, (_, i) => 20001 + i),
      ...Array.from({length: 12}, (_, i) => 30001 + i),
      ...Array.from({length: 7}, (_, i) => 40001 + i),
    ]
    const errors = flatten(read('zh-CN', 'errors.json'))
    for (const code of codes) {
      expect(errors[`errors.${code}`], String(code)).toBeTruthy()
      expect(errorTextOf(code)).not.toBe(String(code)) // 有文案，不是错误码本身
    }
  })

  it('运行时的 i18n 实例里，中英文都能取到全部键', () => {
    setLocale('en-US', {persist: false})
    expect(i18n.global.t('common.save')).toBe('Save')
    expect(i18n.global.t('common.count.apps', {n: 3})).toBe('3 apps')
    expect(i18n.global.t('common.count.apps', {n: 1})).toBe('1 app')
    setLocale('zh-CN', {persist: false})
    expect(i18n.global.t('common.save')).toBe('保存')
    expect(i18n.global.t('common.count.apps', {n: 3})).toBe('3 个应用')
  })
})
