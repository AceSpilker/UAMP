// 配置版本对比的算法：逐行比较两段文本，算出每一行是相同、新增还是删除。
// 只负责"算"，不关心怎么画；PC 与手机两份视图都从这里取结果。

export type DiffLineType = 'same' | 'added' | 'removed'

export interface DiffLine {
  type: DiffLineType
  /** 行内容（不含换行符） */
  text: string
  /** 旧文本里的行号；这一行在旧文本里不存在时为 null */
  oldNo: number | null
  /** 新文本里的行号；这一行在新文本里不存在时为 null */
  newNo: number | null
}

export interface DiffSummary {
  added: number
  removed: number
  same: number
}

/** 超过这个规模（两侧行数的乘积）就不再求最长公共子序列，退化为"全部删除 + 全部新增"，避免卡住页面 */
const MAX_CELLS = 4_000_000

function toLines(text: string | null | undefined): string[] {
  if (!text) return []
  const lines = text.replace(/\r\n?/g, '\n').split('\n')
  // 末尾的换行不算一行
  if (lines.length > 1 && lines[lines.length - 1] === '') lines.pop()
  return lines
}

/** 逐行对比：删除的行排在前面、新增的行排在后面，中间夹着没变的行 */
export function diffLines(
  oldText: string | null | undefined,
  newText: string | null | undefined,
): DiffLine[] {
  const a = toLines(oldText)
  const b = toLines(newText)
  if (a.length * b.length > MAX_CELLS) {
    return [
      ...a.map((text, i) => ({type: 'removed' as const, text, oldNo: i + 1, newNo: null})),
      ...b.map((text, i) => ({type: 'added' as const, text, oldNo: null, newNo: i + 1})),
    ]
  }
  // dp[i][j]：a[i:] 与 b[j:] 的最长公共子序列长度。用一维数组存，宽度是 b 的长度加一
  const n = a.length
  const m = b.length
  const w = m + 1
  const dp = new Int32Array((n + 1) * w)
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      dp[i * w + j] =
        a[i] === b[j]
          ? dp[(i + 1) * w + j + 1] + 1
          : Math.max(dp[(i + 1) * w + j], dp[i * w + j + 1])
    }
  }
  const out: DiffLine[] = []
  let i = 0
  let j = 0
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push({type: 'same', text: a[i], oldNo: i + 1, newNo: j + 1})
      i++
      j++
    } else if (dp[(i + 1) * w + j] >= dp[i * w + j + 1]) {
      out.push({type: 'removed', text: a[i], oldNo: i + 1, newNo: null})
      i++
    } else {
      out.push({type: 'added', text: b[j], oldNo: null, newNo: j + 1})
      j++
    }
  }
  for (; i < n; i++) out.push({type: 'removed', text: a[i], oldNo: i + 1, newNo: null})
  for (; j < m; j++) out.push({type: 'added', text: b[j], oldNo: null, newNo: j + 1})
  return out
}

/** 统计各类行的数量 */
export function summarizeDiff(lines: DiffLine[]): DiffSummary {
  const summary: DiffSummary = {added: 0, removed: 0, same: 0}
  for (const line of lines) summary[line.type]++
  return summary
}
