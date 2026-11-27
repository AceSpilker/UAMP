// 时间与时长格式化，随界面语言变化。函数都定义在模块级：组件里用 useLocaleFormat() 取，组件外也可以直接 import。
import {i18n} from '@/i18n'
import {beijingNow, parseTime} from '@/utils/time'

const t = i18n.global.t

const MINUTE = 60 * 1000
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

/**
 * 日期时间：接口返回的是北京时间字符串，原样显示（只截到分钟），不经过浏览器时区。
 * withSeconds 为 true 时保留秒。
 */
export function formatDateTime(value: string | null | undefined, withSeconds = false): string {
  if (!value) return ''
  return /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$/.test(value) && !withSeconds
    ? value.slice(0, 16)
    : value
}

/** 日期：只取 YYYY-MM-DD */
export function formatDate(value: string | null | undefined): string {
  if (!value) return ''
  return /^\d{4}-\d{2}-\d{2}/.test(value) ? value.slice(0, 10) : value
}

/** 相对时间（"3 分钟前" / "3 min ago"）。超过 30 天直接显示日期 */
export function formatRelative(value: string | null | undefined): string {
  const time = parseTime(value)
  if (!time) return ''
  const diff = beijingNow().diff(time)
  if (diff < MINUTE) return t('common.relative.justNow')
  if (diff < HOUR) return t('common.relative.minutesAgo', {n: Math.round(diff / MINUTE)})
  if (diff < DAY) return t('common.relative.hoursAgo', {n: Math.round(diff / HOUR)})
  if (diff < 30 * DAY) return t('common.relative.daysAgo', {n: Math.round(diff / DAY)})
  return formatDate(value)
}

/** 会话时长（分钟）→ "7 天" / "12 小时" / "90 分钟"：整除天用天，整除小时用小时，否则用分钟 */
export function formatDuration(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined) return ''
  const n = Math.round(minutes)
  if (n > 0 && n % 1440 === 0) return t('common.duration.days', {n: n / 1440})
  if (n > 0 && n % 60 === 0) return t('common.duration.hours', {n: n / 60})
  return t('common.duration.minutes', {n})
}

/** 一段时间（毫秒）→ "6 天 22 小时" / "3 小时 20 分钟" / "5 分钟"；已经过去的显示"已到期" */
export function formatSpan(ms: number): string {
  if (ms <= 0) return t('common.duration.expired')
  const days = Math.floor(ms / DAY)
  const hours = Math.floor((ms % DAY) / HOUR)
  const minutes = Math.floor((ms % HOUR) / MINUTE)
  if (days > 0) {
    return hours > 0
      ? t('common.duration.daysHours', {d: days, h: hours})
      : t('common.duration.days', {n: days})
  }
  if (hours > 0) {
    return minutes > 0
      ? t('common.duration.hoursMinutes', {h: hours, m: minutes})
      : t('common.duration.hours', {n: hours})
  }
  const shown = Math.max(1, minutes)
  return t('common.duration.minutes', {n: shown})
}

export function useLocaleFormat() {
  return {formatDateTime, formatDate, formatRelative, formatDuration, formatSpan}
}
