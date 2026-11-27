// 时间与时长：接口返回的北京时间原样显示，不做时区换算
import {describe, expect, it} from 'vitest'
import {formatDateTime, formatSpan} from '@/composables/useLocaleFormat'
import {parseTime} from '@/utils/time'

describe('formatDateTime', () => {
  it('原样截到分钟，不经过浏览器时区', () => {
    expect(formatDateTime('2026-11-25 21:30:00')).toBe('2026-11-25 21:30')
    expect(formatDateTime('2026-11-25 21:30:00', true)).toBe('2026-11-25 21:30:00')
  })

  it('没有秒的字符串与空值', () => {
    expect(formatDateTime('2026-11-25 21:30')).toBe('2026-11-25 21:30')
    expect(formatDateTime('')).toBe('')
    expect(formatDateTime(null)).toBe('')
  })
})

describe('parseTime', () => {
  it('按墙上时钟解析，字段就是北京时间的年月日时分', () => {
    const parsed = parseTime('2026-11-25 21:30:00')
    expect(parsed?.format('YYYY-MM-DD HH:mm:ss')).toBe('2026-11-25 21:30:00')
  })

  it('非法或空的值返回 null', () => {
    expect(parseTime('not a time')).toBeNull()
    expect(parseTime(null)).toBeNull()
  })
})

describe('formatSpan', () => {
  it('按天的长度', () => {
    expect(formatSpan(6 * 24 * 60 * 60 * 1000 + 22 * 60 * 60 * 1000)).toBe('6 天 22 小时')
    expect(formatSpan(2 * 24 * 60 * 60 * 1000)).toBe('2 天')
  })

  it('按小时的长度', () => {
    expect(formatSpan(3 * 60 * 60 * 1000 + 20 * 60 * 1000)).toBe('3 小时 20 分钟')
    expect(formatSpan(5 * 60 * 60 * 1000)).toBe('5 小时')
  })

  it('不足一分钟按一分钟显示；已经过去的显示已到期', () => {
    expect(formatSpan(30 * 1000)).toBe('1 分钟')
    expect(formatSpan(0)).toBe('已到期')
    expect(formatSpan(-1000)).toBe('已到期')
  })
})
