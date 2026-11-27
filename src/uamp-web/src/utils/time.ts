// 时间工具。接口返回的时间是北京时间（YYYY-MM-DD HH:mm:ss，不带时区），前端原样显示，不做时区换算。
import dayjs from 'dayjs'
import type {Dayjs} from 'dayjs'
import customParseFormat from 'dayjs/plugin/customParseFormat'
import utc from 'dayjs/plugin/utc'
import timezone from 'dayjs/plugin/timezone'

dayjs.extend(customParseFormat)
dayjs.extend(utc)
dayjs.extend(timezone)

export const TIME_FORMAT = 'YYYY-MM-DD HH:mm:ss'
/** 全链路统一用东八区：页面上的"现在"按北京时间算，不看浏览器所在的时区 */
export const BEIJING_TZ = 'Asia/Shanghai'

let serverOffset = 0

/**
 * 用响应头里的 Date 校准本机时钟：之后的"现在"以服务端时间为准。
 * 剩余时间、相对时间都依赖"现在"，客户端时钟不准也不会算错；没有响应头时按 0 处理。
 */
export function syncServerClock(dateHeader: string | null | undefined) {
  const server = dateHeader ? Date.parse(dateHeader) : Number.NaN
  if (Number.isFinite(server)) serverOffset = server - Date.now()
}

/** 现在的时刻（毫秒时间戳），已按服务端时钟校准 */
export function now(): number {
  return Date.now() + serverOffset
}

/**
 * 解析接口返回的北京时间字符串，得到一个"墙上时钟"的 Dayjs（字段就是北京时间的年月日时分秒）。
 * 不要用 new Date(string) 或 dayjs(string)：那样会按浏览器所在时区解释，换个时区显示的时间就变了。
 */
export function parseTime(value: string | null | undefined): Dayjs | null {
  if (!value) return null
  const parsed = dayjs(value, [TIME_FORMAT, 'YYYY-MM-DD HH:mm', 'YYYY-MM-DD'], 'zh-cn', true)
  return parsed.isValid() ? parsed : null
}

/** 北京时间的"现在"，同样是墙上时钟，可以直接与 parseTime 的结果相减 */
export function beijingNow(): Dayjs {
  return dayjs(dayjs(now()).tz(BEIJING_TZ).format(TIME_FORMAT), TIME_FORMAT)
}
