// 应用卡片与应用分组在门户里的配色与图标判断。分组按它在菜单里的序号取色，同一分组始终是同一种颜色。

const GROUP_TONES = [
  'indigo',
  'cyan',
  'violet',
  'teal',
  'amber',
  'pink',
  'green',
  'orange',
  'rose',
  'slate',
] as const

/** 第 index 个分组的色相（global.scss 里的 tone--* 类名） */
export function groupTone(index: number): string {
  return GROUP_TONES[((index % GROUP_TONES.length) + GROUP_TONES.length) % GROUP_TONES.length]
}

/** 分组图标是不是图片地址（base64 或 URL）；不是时显示分组名称的首个字符 */
export function isImageSource(icon: string | null | undefined): boolean {
  return !!icon && /^(data:|https?:|\/)/i.test(icon)
}

export function firstChar(text: string): string {
  return Array.from(text.trim())[0]?.toUpperCase() ?? ''
}
