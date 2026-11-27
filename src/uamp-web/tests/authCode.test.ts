// 授权码的规范化与分组展示
import {describe, expect, it} from 'vitest'
import {
  AUTH_CODE_BODY_LENGTH,
  formatAuthCode,
  groupAuthCode,
  normalizeAuthCode,
} from '@/utils/authCode'

describe('normalizeAuthCode', () => {
  it('转大写，去掉空格、连字符与下划线', () => {
    expect(normalizeAuthCode('uamp abcd efg')).toBe('UAMPABCDEFG')
    expect(normalizeAuthCode('UAMP-ABCDE-FGHIJ-KLMNP')).toBe('UAMPABCDEFGHJKLMNP')
    expect(normalizeAuthCode('uamp_abcde-fghij_klmnp')).toBe('UAMPABCDEFGHJKLMNP')
  })

  it('空值与非字符串不会报错', () => {
    expect(normalizeAuthCode('')).toBe('')
    expect(normalizeAuthCode(null)).toBe('')
    expect(normalizeAuthCode(undefined)).toBe('')
    expect(normalizeAuthCode(123)).toBe('123')
  })

  it('系统生成的授权码：5 位前缀 + 20 位正文', () => {
    expect(normalizeAuthCode('UAMP-ABCDE-FGHIJ-KLMNP').length).toBe(5 + AUTH_CODE_BODY_LENGTH)
  })
})

describe('groupAuthCode', () => {
  it('每 5 位插入一个连字符，从左往右', () => {
    expect(groupAuthCode('UAMPABCDEFGHJKLMNP')).toBe('UAMP-ABCDE-FGHIJ-KLMNP')
  })

  it('最后不足 5 位的部分不单独加连字符', () => {
    expect(groupAuthCode('ABCDEFG')).toBe('ABCDE-FG')
  })

  it('恰好整除时末尾没有连字符', () => {
    expect(groupAuthCode('ABCDEFGHIJ')).toBe('ABCDE-FGHIJ')
  })

  it('可以改变分组长度', () => {
    expect(groupAuthCode('ABCDEFG', 3)).toBe('ABC-DEF-G')
  })

  it('空串返回空串', () => {
    expect(groupAuthCode('')).toBe('')
  })
})

describe('formatAuthCode', () => {
  it('系统生成的授权码保留前缀，正文按 5 位一组', () => {
    expect(formatAuthCode('uamp abcde fghij klmnp', 'generated')).toBe('UAMP-ABCDE-FGHIJ-KLMNP')
  })

  it('自定义授权码原样显示（只做规范化），即使长度与系统生成的一样', () => {
    expect(formatAuthCode('UAMP-ABCDE-FGHIJ-KLMNP', 'custom')).toBe('UAMPABCDEFGHJKLMNP')
  })

  it('系统生成但正文不足 20 位时不拆前缀', () => {
    expect(formatAuthCode('ABCDE', 'generated')).toBe('ABCDE')
  })
})
