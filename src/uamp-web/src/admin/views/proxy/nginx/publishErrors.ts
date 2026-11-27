// 发布 / 回滚失败信息的统一整理：校验（发布与回滚共用同一套失败处理）。
// 30007 带 emerg 输出、30009 需要重新预览、30011/30012 带分步结果、30012 是最高级别告警。
import {isBizError} from '@/api/http'
import {errorDetail, errorText} from '@/i18n/errors'
import type {Conflict, Step} from '@/types'

export interface PublishFailure {
  /** 主文案（语言包里按错误码取） */
  text: string
  /** data.detail 附加说明 */
  detail: string
  /** 30007 的 nginx -t emerg 输出（带文件与行号） */
  output: string
  /** 30011 / 30012 的分步结果 */
  steps: Step[]
  /** 预览阶段发现的规则冲突（还没到发布那一步） */
  conflicts: Conflict[]
  /** 30012：回滚也失败，需要人工处理，最高级别样式 */
  fatal: boolean
  /** 30009：规则已变更，需要重新预览 */
  stale: boolean
}

export function readPublishFailure(err: unknown): PublishFailure {
  const code = isBizError(err) ? err.code : 0
  const data = isBizError(err) ? err.data : undefined
  return {
    text: errorText(err),
    detail: errorDetail(err),
    output: code === 30007 && typeof data?.output === 'string' ? data.output : '',
    steps: code === 30011 || code === 30012 ? (data?.steps ?? []) : [],
    conflicts: code === 30003 ? (data?.conflicts ?? []) : [],
    fatal: code === 30012,
    stale: code === 30009,
  }
}

/** 没有失败的空值 */
export function emptyFailure(): PublishFailure {
  return {
    text: '',
    detail: '',
    output: '',
    steps: [],
    conflicts: [],
    fatal: false,
    stale: false,
  }
}
