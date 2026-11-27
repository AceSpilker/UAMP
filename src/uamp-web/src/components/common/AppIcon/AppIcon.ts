// 应用图标：接口返回 base64 图片时显示图片，否则显示名称首字母的色块。色块的颜色由名称决定，同一个应用始终是同一种颜色。

/** 图标尺寸：xs 22、sm 30、md 38、lg 50、xl 64（像素），与 global.scss 里的十种色相配套 */
export type AppIconSize = 'xs' | 'sm' | 'md' | 'lg' | 'xl'

const TONES = [
  'indigo',
  'violet',
  'pink',
  'cyan',
  'teal',
  'green',
  'amber',
  'orange',
  'rose',
  'slate',
] as const

/** 按名称取一种色相：同名的结果稳定，不同名称尽量分散 */
export function toneOf(seed: string): (typeof TONES)[number] {
  let hash = 0
  for (const ch of seed) hash = (hash * 31 + (ch.codePointAt(0) ?? 0)) >>> 0
  return TONES[hash % TONES.length]
}

/** 名称的首个字符（大写）；没有名称时返回空串 */
export function initialOf(name: string): string {
  return Array.from(name.trim())[0]?.toUpperCase() ?? ''
}
