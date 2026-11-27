// 枚举值的字典：取值 → 语言包键 + 色调。两端的状态标签（StatusTag）、筛选项的下拉框都从这里取。
// 取值来自接口契约；文案在语言包 common.status.* 里。
import {i18n} from '@/i18n'
import type {
  AccessResult,
  AlertLevel,
  AuthCodeKind,
  AuthCodeStatus,
  ChangeType,
  ConfigStatus,
  ConflictType,
  HealthStatus,
  HostHeaderMode,
  IconSource,
  IconStatus,
  OperationResult,
  PathMode,
  PublishStatus,
  SessionEndReason,
  SessionStatus,
  TriggerType,
} from '@/types'

/** 状态标签的色调：ok 绿、warn 橙、bad 红、mute 灰、info 紫 */
export type Tone = 'ok' | 'warn' | 'bad' | 'mute' | 'info'

export interface DictEntry {
  /** 语言包键 */
  key: string
  tone: Tone
}

type Def<V extends string> = Record<V, DictEntry>

const CONFIG: Def<ConfigStatus> = {
  pending: {key: 'common.status.config.pending', tone: 'warn'},
  published: {key: 'common.status.config.published', tone: 'ok'},
  conflict: {key: 'common.status.config.conflict', tone: 'bad'},
  disabled: {key: 'common.status.config.disabled', tone: 'mute'},
}

const HEALTH: Def<HealthStatus> = {
  unknown: {key: 'common.status.health.unknown', tone: 'mute'},
  checking: {key: 'common.status.health.checking', tone: 'info'},
  healthy: {key: 'common.status.health.healthy', tone: 'ok'},
  unhealthy: {key: 'common.status.health.unhealthy', tone: 'bad'},
}

const CODE: Def<AuthCodeStatus> = {
  pending: {key: 'common.status.code.pending', tone: 'mute'},
  active: {key: 'common.status.code.active', tone: 'ok'},
  disabled: {key: 'common.status.code.disabled', tone: 'bad'},
  expired: {key: 'common.status.code.expired', tone: 'bad'},
  exhausted: {key: 'common.status.code.exhausted', tone: 'warn'},
  not_started: {key: 'common.status.code.not_started', tone: 'info'},
}

const SESSION: Def<SessionStatus> = {
  active: {key: 'common.status.session.active', tone: 'ok'},
  ended: {key: 'common.status.session.ended', tone: 'mute'},
  revoked: {key: 'common.status.session.revoked', tone: 'bad'},
  expired: {key: 'common.status.session.expired', tone: 'warn'},
}

const END_REASON: Def<SessionEndReason> = {
  LOGOUT: {key: 'common.status.endReason.LOGOUT', tone: 'mute'},
  EXPIRED: {key: 'common.status.endReason.EXPIRED', tone: 'warn'},
  CODE_DISABLED: {key: 'common.status.endReason.CODE_DISABLED', tone: 'bad'},
  CODE_EXPIRED: {key: 'common.status.endReason.CODE_EXPIRED', tone: 'bad'},
  CODE_REISSUED: {key: 'common.status.endReason.CODE_REISSUED', tone: 'info'},
  CODE_DELETED: {key: 'common.status.endReason.CODE_DELETED', tone: 'bad'},
  REVOKED_BY_ADMIN: {key: 'common.status.endReason.REVOKED_BY_ADMIN', tone: 'bad'},
}

const ACCESS_RESULT: Def<AccessResult> = {
  allow: {key: 'common.status.accessResult.allow', tone: 'ok'},
  unauthorized: {key: 'common.status.accessResult.unauthorized', tone: 'bad'},
  forbidden: {key: 'common.status.accessResult.forbidden', tone: 'warn'},
  error: {key: 'common.status.accessResult.error', tone: 'bad'},
}

const RESULT: Def<OperationResult> = {
  success: {key: 'common.status.result.success', tone: 'ok'},
  failed: {key: 'common.status.result.failed', tone: 'bad'},
}

const PUBLISH: Def<PublishStatus> = {
  success: {key: 'common.status.publish.success', tone: 'ok'},
  failed: {key: 'common.status.publish.failed', tone: 'bad'},
  rolled_back: {key: 'common.status.publish.rolled_back', tone: 'warn'},
}

const TRIGGER: Def<TriggerType> = {
  manual: {key: 'common.status.trigger.manual', tone: 'info'},
  rollback: {key: 'common.status.trigger.rollback', tone: 'warn'},
}

const KIND: Def<AuthCodeKind> = {
  generated: {key: 'common.status.kind.generated', tone: 'info'},
  custom: {key: 'common.status.kind.custom', tone: 'warn'},
}

const ICON_SOURCE: Def<IconSource> = {
  auto: {key: 'common.status.iconSource.auto', tone: 'info'},
  manual: {key: 'common.status.iconSource.manual', tone: 'info'},
  '': {key: 'common.status.iconSource.none', tone: 'mute'},
}

const ICON_STATUS: Def<IconStatus | 'none'> = {
  ok: {key: 'common.status.iconStatus.ok', tone: 'ok'},
  unchanged: {key: 'common.status.iconStatus.unchanged', tone: 'mute'},
  not_found: {key: 'common.status.iconStatus.not_found', tone: 'warn'},
  invalid: {key: 'common.status.iconStatus.invalid', tone: 'bad'},
  unreachable: {key: 'common.status.iconStatus.unreachable', tone: 'bad'},
  none: {key: 'common.status.iconStatus.none', tone: 'mute'},
}

const CONFLICT: Def<ConflictType> = {
  duplicate: {key: 'common.status.conflict.duplicate', tone: 'bad'},
  prefix: {key: 'common.status.conflict.prefix', tone: 'bad'},
  reserved: {key: 'common.status.conflict.reserved', tone: 'bad'},
  invalid: {key: 'common.status.conflict.invalid', tone: 'bad'},
}

const CHANGE: Def<ChangeType> = {
  added: {key: 'common.status.change.added', tone: 'ok'},
  modified: {key: 'common.status.change.modified', tone: 'warn'},
  removed: {key: 'common.status.change.removed', tone: 'bad'},
}

const PATH_MODE: Def<PathMode> = {
  keep: {key: 'common.status.pathMode.keep', tone: 'info'},
  strip: {key: 'common.status.pathMode.strip', tone: 'info'},
}

const HOST_HEADER_MODE: Def<HostHeaderMode> = {
  platform: {key: 'common.status.hostHeaderMode.platform', tone: 'info'},
  upstream: {key: 'common.status.hostHeaderMode.upstream', tone: 'info'},
}

const LEVEL: Def<AlertLevel> = {
  error: {key: 'common.status.level.error', tone: 'bad'},
  warning: {key: 'common.status.level.warning', tone: 'warn'},
  info: {key: 'common.status.level.info', tone: 'info'},
}

const FAMILIES = {
  config: CONFIG,
  health: HEALTH,
  code: CODE,
  session: SESSION,
  endReason: END_REASON,
  accessResult: ACCESS_RESULT,
  result: RESULT,
  publish: PUBLISH,
  trigger: TRIGGER,
  kind: KIND,
  iconSource: ICON_SOURCE,
  iconStatus: ICON_STATUS,
  conflict: CONFLICT,
  change: CHANGE,
  pathMode: PATH_MODE,
  hostHeaderMode: HOST_HEADER_MODE,
  level: LEVEL,
} as const satisfies Record<string, Def<string>>

/** 字典族：接口里成组出现的枚举 */
export type DictFamily = keyof typeof FAMILIES
/** 某个字典族里的合法取值 */
export type DictValue<F extends DictFamily> = keyof (typeof FAMILIES)[F]

/** 启用 / 停用（接口里是布尔值 is_active） */
const ACTIVE = {
  enabled: {key: 'common.status.active.enabled', tone: 'ok'},
  disabled: {key: 'common.status.active.disabled', tone: 'mute'},
} as const satisfies Record<string, DictEntry>

/** 取某个值的字典项（语言包键 + 色调）；不在字典里时返回 null */
export function dictEntry<F extends DictFamily>(
  family: F,
  value: DictValue<F> | string | null | undefined,
): DictEntry | null {
  if (value === null || value === undefined) return null
  const def = FAMILIES[family] as Record<string, DictEntry | undefined>
  return def[value] ?? null
}

/** 某个值的语言包键；不在字典里时返回 null */
export function dictKey<F extends DictFamily>(
  family: F,
  value: DictValue<F> | string | null | undefined,
): string | null {
  return dictEntry(family, value)?.key ?? null
}

/** 某个值的色调；不在字典里时按中性色 */
export function dictTone<F extends DictFamily>(
  family: F,
  value: DictValue<F> | string | null | undefined,
): Tone {
  return dictEntry(family, value)?.tone ?? 'mute'
}

/** 启用 / 停用的字典项 */
export function activeEntry(isActive: boolean): DictEntry {
  return isActive ? ACTIVE.enabled : ACTIVE.disabled
}

/** 某个字典族的全部取值（做筛选项的下拉框用），顺序与这里声明的一致 */
export function dictValues<F extends DictFamily>(family: F): DictValue<F>[] {
  return Object.keys(FAMILIES[family]) as DictValue<F>[]
}

const t = i18n.global.t

/** 某个取值的文案；不在字典里时原样显示取值 */
export function dictLabel<F extends DictFamily>(
  family: F,
  value: DictValue<F> | string | null | undefined,
): string {
  const key = dictKey(family, value)
  return key ? t(key) : String(value ?? '')
}

/** 状态标签（StatusTag）要的文案与色调 */
export function statusProps<F extends DictFamily>(
  family: F,
  value: DictValue<F> | string | null | undefined,
): {label: string; tone: Tone} {
  return {label: dictLabel(family, value), tone: dictTone(family, value)}
}

/** 启用 / 停用的状态标签 */
export function activeProps(isActive: boolean): {label: string; tone: Tone} {
  return {
    label: t(ACTIVE[isActive ? 'enabled' : 'disabled'].key),
    tone: ACTIVE[isActive ? 'enabled' : 'disabled'].tone,
  }
}

/** 某个字典族的全部选项（筛选项的下拉框用） */
export function dictOptions<F extends DictFamily>(
  family: F,
): {label: string; value: DictValue<F>}[] {
  return dictValues(family).map((value) => ({label: dictLabel(family, value), value}))
}
