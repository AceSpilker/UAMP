// 日志查看的逻辑（错误日志尾部）：给每一行按级别归类，决定用什么颜色显示。PC 与手机两份视图共用。

export type LogLevel = 'error' | 'warn' | 'info'

/** Nginx 错误日志的一行：2026/11/25 21:30:00 [error] 123#0: ...；也兼容带 pid/tid 的写法 */
const LEVEL_RE = /\[(emerg|alert|crit|error|warn|notice|info|debug)\]/i

/** 取这一行的级别（没有级别标记时按 info） */
export function logLevel(line: string): LogLevel {
  const hit = LEVEL_RE.exec(line)?.[1]?.toLowerCase()
  if (hit === 'emerg' || hit === 'alert' || hit === 'crit' || hit === 'error') return 'error'
  if (hit === 'warn') return 'warn'
  return 'info'
}

/** 把日志文本拆成带级别的行 */
export function toLogLines(text: string | null | undefined): {text: string; level: LogLevel}[] {
  if (!text) return []
  return text
    .replace(/\r\n?/g, '\n')
    .split('\n')
    .filter((line) => line !== '')
    .map((text) => ({text, level: logLevel(text)}))
}

/** 行数选项（与接口的上限 1000 对齐） */
export const LOG_LINES_OPTIONS = [50, 200, 500, 1000] as const
