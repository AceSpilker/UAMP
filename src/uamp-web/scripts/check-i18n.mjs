// 语言包检查（构建的第一步，pnpm i18n:check）。
// 语言包按命名空间拆成 locales/<语言>/<命名空间>.json，一个文件一个命名空间，所以逐个文件比较：
//   1. 一种语言里有的命名空间文件，另一种语言里也必须有；
//   2. 每个文件在两种语言里的键集合完全相同（多了、少了都报，避免英文界面露出键名）；
//   3. 同一个键的具名占位符（{name}）集合相同；
//   4. 同一个键的复数写法（用 | 分隔的段数）相同；
//   5. 文件的顶层键必须只有一个，且等于文件名（命名空间）。
import {readdirSync, readFileSync} from 'node:fs'
import {join} from 'node:path'

const ROOT = 'src/i18n/locales'
const BASE = 'zh-CN' // 中文是默认语言，以它为准
const OTHER = 'en-US'
const PLACEHOLDER = /\{(\w+)\}/g
// 字面量插值（{'|'} 这种写出来的 | 不是复数分隔符）
const LITERAL = /\{'[^']*'\}/g

/** 把嵌套对象摊平成 { 'a.b.c': '文案' } */
function flatten(obj, prefix = '', out = {}) {
  for (const [key, value] of Object.entries(obj)) {
    const path = prefix ? `${prefix}.${key}` : key
    if (value !== null && typeof value === 'object' && !Array.isArray(value))
      flatten(value, path, out)
    else out[path] = value
  }
  return out
}

function readMessages(lang, file) {
  const full = join(ROOT, lang, file)
  const json = JSON.parse(readFileSync(full, 'utf8'))
  return {full, json}
}

function placeholders(message) {
  if (typeof message !== 'string') return []
  return [...new Set([...message.matchAll(PLACEHOLDER)].map((m) => m[1]))].sort()
}

function pluralForms(message) {
  if (typeof message !== 'string') return 1
  return message.replace(LITERAL, '').split('|').length
}

function diff(a, b) {
  return a.filter((x) => !b.includes(x))
}

const problems = []
const baseDir = join(ROOT, BASE)
const otherDir = join(ROOT, OTHER)
const baseFiles = readdirSync(baseDir)
  .filter((f) => f.endsWith('.json'))
  .sort()
const otherFiles = readdirSync(otherDir)
  .filter((f) => f.endsWith('.json'))
  .sort()

for (const file of baseFiles) {
  if (!otherFiles.includes(file)) problems.push(`${OTHER} 里缺少语言包文件 ${file}`)
}
for (const file of otherFiles) {
  if (!baseFiles.includes(file)) problems.push(`${BASE} 里缺少语言包文件 ${file}`)
}

for (const file of baseFiles.filter((f) => otherFiles.includes(f))) {
  const namespace = file.replace(/\.json$/, '')
  let base
  let other
  try {
    base = readMessages(BASE, file)
    other = readMessages(OTHER, file)
  } catch (err) {
    problems.push(`${file}：读取失败（${err.message}）`)
    continue
  }
  for (const {full, json} of [base, other]) {
    const keys = Object.keys(json)
    if (keys.length !== 1 || keys[0] !== namespace) {
      problems.push(
        `${full}：顶层键必须只有命名空间 "${namespace}" 一个，现在是 [${keys.join(', ')}]`,
      )
    }
  }
  if (problems.some((p) => p.startsWith(base.full) || p.startsWith(other.full))) continue

  const baseKeys = flatten(base.json)
  const otherKeys = flatten(other.json)
  const basePaths = Object.keys(baseKeys)
  const otherPaths = Object.keys(otherKeys)
  for (const key of diff(basePaths, otherPaths)) problems.push(`${other.full}：缺少键 ${key}`)
  for (const key of diff(otherPaths, basePaths)) problems.push(`${other.full}：多出键 ${key}`)

  for (const key of basePaths.filter((k) => otherPaths.includes(k))) {
    const a = baseKeys[key]
    const b = otherKeys[key]
    const label = `${namespace}:${key}`
    if (typeof a !== 'string' || typeof b !== 'string') {
      if (typeof a !== typeof b)
        problems.push(`${label}：两种语言的值类型不一致（${typeof a} / ${typeof b}）`)
      continue
    }
    const pa = placeholders(a)
    const pb = placeholders(b)
    if (pa.join(',') !== pb.join(',')) {
      problems.push(
        `${label}：占位符不一致（${BASE}: {${pa.join('}, {')}} / ${OTHER}: {${pb.join('}, {')}}）`,
      )
    }
    if (pluralForms(a) !== pluralForms(b)) {
      problems.push(
        `${label}：复数写法不一致（${BASE}: ${pluralForms(a)} 段 / ${OTHER}: ${pluralForms(b)} 段）`,
      )
    }
  }
}

if (problems.length > 0) {
  console.error(`语言包检查未通过（${problems.length} 处）：`)
  console.error(problems.map((p) => `  - ${p}`).join('\n'))
  process.exit(1)
}
const count = (lang) =>
  baseFiles.reduce(
    (n, f) =>
      n + Object.keys(flatten(JSON.parse(readFileSync(join(ROOT, lang, f), 'utf8')))).length,
    0,
  )
console.log(
  `语言包检查通过（${baseFiles.length} 个命名空间，${BASE} ${count(BASE)} 条 / ${OTHER} ${count(OTHER)} 条）`,
)
