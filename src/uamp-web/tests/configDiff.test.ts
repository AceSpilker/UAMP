// 配置版本对比的算法：逐行算出相同、新增、删除
import {describe, expect, it} from 'vitest'
import {diffLines, summarizeDiff} from '@/components/common/ConfigDiff/ConfigDiff'

const text = (lines: string[]) => lines.join('\n')

describe('diffLines', () => {
  it('两段相同：全部是相同的行，行号对得上', () => {
    const lines = diffLines(text(['a', 'b', 'c']), text(['a', 'b', 'c']))
    expect(lines.map((line) => line.type)).toEqual(['same', 'same', 'same'])
    expect(lines[1]).toEqual({type: 'same', text: 'b', oldNo: 2, newNo: 2})
  })

  it('新增的行标记为 added，带新行号', () => {
    const lines = diffLines(text(['a', 'c']), text(['a', 'b', 'c']))
    expect(lines).toEqual([
      {type: 'same', text: 'a', oldNo: 1, newNo: 1},
      {type: 'added', text: 'b', oldNo: null, newNo: 2},
      {type: 'same', text: 'c', oldNo: 2, newNo: 3},
    ])
  })

  it('删除的行标记为 removed，带旧行号', () => {
    const lines = diffLines(text(['a', 'b', 'c']), text(['a', 'c']))
    expect(lines[1]).toEqual({type: 'removed', text: 'b', oldNo: 2, newNo: null})
  })

  it('一行被修改：先列删除的旧行，再列新增的新行', () => {
    const lines = diffLines(
      text(['upstream a {', '    server 10.0.0.1:80;', '}']),
      text(['upstream a {', '    server 10.0.0.2:8080;', '}']),
    )
    expect(lines.map((line) => [line.type, line.oldNo, line.newNo])).toEqual([
      ['same', 1, 1],
      ['removed', 2, null],
      ['added', null, 2],
      ['same', 3, 3],
    ])
  })

  it('顺序保持：公共行不会被打乱', () => {
    const oldText = text(['location /a/', 'location /b/', 'location /c/', 'location /d/'])
    const newText = text(['location /a/', 'location /c/', 'location /d/', 'location /e/'])
    expect(diffLines(oldText, newText).map((line) => line.type)).toEqual([
      'same',
      'removed',
      'same',
      'same',
      'added',
    ])
  })

  it('兼容 Windows 换行；末尾的换行不算一行', () => {
    expect(diffLines('a\r\nb\r\n', 'a\nb\n')).toEqual([
      {type: 'same', text: 'a', oldNo: 1, newNo: 1},
      {type: 'same', text: 'b', oldNo: 2, newNo: 2},
    ])
  })

  it('一侧为空：全部是新增或全部是删除', () => {
    expect(diffLines('', 'x').every((line) => line.type === 'added')).toBe(true)
    expect(diffLines(null, 'x')).toHaveLength(1)
    expect(diffLines('x', undefined)[0]?.type).toBe('removed')
    expect(diffLines(null, null)).toEqual([])
  })

  it('超长文本退化为全部删除 + 全部新增，不会卡住', () => {
    const oldText = text(Array.from({length: 2100}, (_, i) => `old ${i}`))
    const newText = text(Array.from({length: 2100}, (_, i) => `new ${i}`))
    const lines = diffLines(oldText, newText)
    expect(lines).toHaveLength(4200)
    expect(lines[0]?.type).toBe('removed')
    expect(lines[2100]?.type).toBe('added')
  })
})

describe('summarizeDiff', () => {
  it('统计各类行的数量', () => {
    const lines = diffLines(text(['a', 'b', 'c']), text(['a', 'x', 'c', 'd']))
    expect(summarizeDiff(lines)).toEqual({added: 2, removed: 1, same: 2})
    expect(summarizeDiff([])).toEqual({added: 0, removed: 0, same: 0})
  })
})
