<!-- 授权码管理（手机，Vant）：卡片列表（检索区固定、下拉刷新、上拉加载）；生成 / 编辑 / 延期 / 重新签发
     都从底部弹出，字段与 PC 一致；明文结果与 PC 的 CodeRevealDialog 行为一致（不可点遮罩关闭）。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import CardList from '@/components/mobile/CardList/CardList.vue'
import FormSheet from '@/components/mobile/FormSheet/FormSheet.vue'
import DetailSheet from '@/components/mobile/DetailSheet/DetailSheet.vue'
import AppPicker from '@/components/mobile/AppPicker/AppPicker.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import CodeRevealSheet from './components/CodeRevealSheetMobile.vue'
import DateTimePick from './components/DateTimePickMobile.vue'
import {formatDateTime, formatDuration} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import {normalizeAuthCode} from '@/utils/authCode'
import type {AuthCodePageState} from './useAuthCodeList'
import type {AuthCode, SessionInfo, SessionStatus} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AuthCodePageState>()
const {t} = useI18n()
const state = useViewProps(props)

/* ---------- 卡片上的说明文字 ---------- */

/** 有效期至：结束时间空 = 永久有效 */
function validText(row: AuthCode): string {
  return row.expire_at ? formatDateTime(row.expire_at) : t('auth.code.validForever')
}

function usageText(row: AuthCode): string {
  return `${row.usage_count} / ${row.max_usage || t('common.unlimited')}`
}

function onlineText(row: AuthCode): string {
  return `${row.online_sessions} / ${row.max_concurrent_sessions || t('common.unlimited')}`
}

/* ---------- 行内"更多"操作 ---------- */

interface SheetAction {
  key: 'edit' | 'assign' | 'reissue' | 'expire' | 'kick' | 'toggle' | 'delete'
  name: string
  color?: string
}

/** 每一行的"更多"面板项：延期与在线会话在卡片行内，其余收进面板（按权限点过滤） */
function sheetActionsFor(row: AuthCode): SheetAction[] {
  const items: SheetAction[] = []
  if (state.canUpdate) items.push({key: 'edit', name: t('common.edit')})
  if (state.canAssign) items.push({key: 'assign', name: t('auth.code.more.assign')})
  if (state.canReissue) items.push({key: 'reissue', name: t('auth.code.more.reissue')})
  if (state.canExtend) items.push({key: 'expire', name: t('auth.code.more.expire')})
  if (state.canRevoke) items.push({key: 'kick', name: t('auth.code.more.kick')})
  if (state.canEnable)
    items.push({
      key: 'toggle',
      name: t(row.status === 'active' ? 'common.disable' : 'common.enable'),
    })
  if (state.canDelete) items.push({key: 'delete', name: t('common.delete'), color: '#dc2626'})
  return items
}

const sheetOpen = ref(false)
const sheetRow = ref<AuthCode | null>(null)
const sheetActions = computed<SheetAction[]>(() =>
  sheetRow.value ? sheetActionsFor(sheetRow.value) : [],
)

function openSheet(row: AuthCode) {
  sheetRow.value = row
  sheetOpen.value = true
}

function onSheetSelect(action: SheetAction) {
  const row = sheetRow.value
  sheetOpen.value = false
  if (!row) return
  if (action.key === 'edit') state.openEdit(row)
  else if (action.key === 'assign') state.assignLink(row)
  else if (action.key === 'reissue') state.openReissue(row)
  else if (action.key === 'expire') void state.expireNow(row)
  else if (action.key === 'kick') void state.kickAll(row)
  else if (action.key === 'toggle') void state.toggleActive(row)
  else if (action.key === 'delete') void state.askDelete(row)
}

/* ---------- 检索区 ---------- */

const statusFilterOptions = computed(() => [
  {text: t('auth.code.statusAll'), value: ''},
  ...state.statusOptions.map((o) => ({text: o.label, value: o.value})),
])

/* ---------- 生成表单的会话时长（picker）与自定义分钟数 ---------- */

const durPickOpen = ref(false)
const durColumns = computed(() =>
  state.durationOptions.map((o) => ({text: o.label, value: o.value})),
)
const durationText = computed(() => {
  if (state.genForm.durationPreset !== 0) return formatDuration(state.genForm.durationPreset)
  return t('auth.field.durationCustom')
})

function onDurPick(options: {selectedOptions: Array<{text?: string; value?: number | string}>}) {
  const first = options.selectedOptions?.[0]
  if (first && typeof first.value === 'number') state.genForm.durationPreset = first.value
  durPickOpen.value = false
}

/* ---------- 日期时间选择：一个弹层服务五个字段 ---------- */

type PickTarget = 'genStart' | 'genExpire' | 'editStart' | 'editExpire' | 'extend'

const pickTarget = ref<PickTarget | null>(null)
const pickShow = computed({
  get: () => pickTarget.value !== null,
  set: (value: boolean) => {
    if (!value) pickTarget.value = null
  },
})
const pickTitle = computed(() => {
  switch (pickTarget.value) {
    case 'genStart':
    case 'editStart':
      return t('auth.field.startAt')
    case 'genExpire':
    case 'editExpire':
      return t('auth.field.expireAt')
    default:
      return t('auth.field.expireAt')
  }
})
const pickValue = computed(() => {
  switch (pickTarget.value) {
    case 'genStart':
      return state.genForm.start_at
    case 'genExpire':
      return state.genForm.expire_at
    case 'editStart':
      return state.editForm.start_at
    case 'editExpire':
      return state.editForm.expire_at
    default:
      return state.extendForm.expire_at
  }
})
const pickClearable = computed(
  () =>
    pickTarget.value === 'genExpire' ||
    pickTarget.value === 'editExpire' ||
    pickTarget.value === 'extend',
)

function onPickConfirm(value: string) {
  const target = pickTarget.value
  pickTarget.value = null
  if (target === null) return
  if (target === 'genStart') state.genForm.start_at = value
  else if (target === 'genExpire') state.genForm.expire_at = value
  else if (target === 'editStart') state.editForm.start_at = value
  else if (target === 'editExpire') state.editForm.expire_at = value
  else state.extendForm.expire_at = value
}

/* ---------- 生成表单里的自定义授权码输入 ---------- */

function normalizeGenCustom() {
  state.genForm.custom = normalizeAuthCode(state.genForm.custom)
}

function normalizeReissueCode() {
  state.reissueForm.code = normalizeAuthCode(state.reissueForm.code)
}

/* ---------- 会话列表 ---------- */

function sessStatusProps(session: SessionInfo) {
  return statusProps('session', session.status as SessionStatus)
}

function endReasonProps(session: SessionInfo) {
  return statusProps('endReason', session.end_reason)
}
</script>

<template>
  <div class="mcode">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="state.finished"
      :empty="state.rows.length === 0"
      :error="state.error"
      :empty-text="t('common.noData')"
      @refresh="state.refresh()"
      @load="state.loadMore()"
    >
      <template #search>
        <van-search
          v-model="state.query.keyword"
          shape="round"
          :placeholder="t('auth.code.searchPlaceholder')"
          @search="state.search()"
          @clear="state.search()"
        />
        <van-dropdown-menu>
          <van-dropdown-item
            v-model="state.query.status"
            :options="statusFilterOptions"
            @change="state.search()"
          />
        </van-dropdown-menu>
        <div v-if="state.canCreate" class="mcode__tools">
          <van-button size="small" type="primary" icon="plus" @click="state.openGenerate()">
            {{ t('auth.code.create') }}
          </van-button>
        </div>
      </template>

      <article v-for="row in state.rows" :key="row.id" class="mcode__card">
        <div class="mcode__top">
          <div class="mcode__text">
            <b>{{ row.name }}</b>
            <i class="u-mono">{{ row.code_hint }}</i>
          </div>
          <van-tag v-if="row.kind === 'custom'" plain type="warning">
            {{ t('common.status.kind.custom') }}
          </van-tag>
          <StatusTag v-bind="statusProps('code', row.status)" />
        </div>
        <div class="mcode__fields">
          <span>
            <i>{{ t('auth.code.col.validUntil') }}</i>
            <b>{{ validText(row) }}</b>
          </span>
          <span>
            <i>{{ t('auth.code.col.duration') }}</i>
            <b>{{ formatDuration(row.session_duration_minutes) }}</b>
          </span>
          <span>
            <i>{{ t('auth.code.col.usage') }}</i>
            <b>{{ usageText(row) }}</b>
          </span>
          <span>
            <i>{{ t('auth.code.col.online') }}</i>
            <b>{{ onlineText(row) }}</b>
          </span>
        </div>
        <div class="mcode__acts">
          <van-button
            v-if="state.canExtend"
            size="small"
            plain
            type="primary"
            @click="state.openExtend(row)"
          >
            {{ t('auth.code.more.extend') }}
          </van-button>
          <van-button v-if="state.canRevoke" size="small" plain @click="state.openSessions(row)">
            {{ t('auth.code.sessions') }}
          </van-button>
          <van-button
            v-if="sheetActionsFor(row).length"
            size="small"
            plain
            icon="ellipsis"
            @click="openSheet(row)"
          />
        </div>
      </article>
    </CardList>

    <!-- 行内"更多" -->
    <van-action-sheet
      :show="sheetOpen"
      :actions="sheetActions"
      close-on-click-action
      :cancel-text="t('common.cancel')"
      @select="onSheetSelect"
      @update:show="sheetOpen = $event"
    />

    <!-- 生成授权码：底部弹层 -->
    <FormSheet
      v-model="state.genOpen"
      :title="t('auth.code.create')"
      :saving="state.genSaving"
      @submit="state.submitGenerate()"
    >
      <div class="mform">
        <p class="mform__sec">{{ t('auth.field.sectionKind') }}</p>
        <van-cell-group inset>
          <van-field :label="t('auth.field.kind')">
            <template #input>
              <van-radio-group v-model="state.genForm.kind" direction="horizontal">
                <van-radio name="generated">{{ t('common.status.kind.generated') }}</van-radio>
                <van-radio v-if="state.customEnabled" name="custom">
                  {{ t('common.status.kind.custom') }}
                </van-radio>
              </van-radio-group>
            </template>
          </van-field>
          <template v-if="state.genForm.kind === 'generated'">
            <van-field
              v-model="state.genForm.prefix"
              :label="t('auth.field.prefix')"
              :placeholder="state.prefixDefault || 'UAMP'"
              maxlength="8"
              class="u-mono"
              clearable
            />
            <van-field :label="t('auth.field.count')" :error-message="state.genFieldErrors.count">
              <template #input>
                <van-stepper
                  :model-value="Number(state.genForm.count) || 1"
                  integer
                  :min="1"
                  :max="100"
                  @update:model-value="state.genForm.count = String($event)"
                />
              </template>
            </van-field>
            <p class="mform__hint">{{ t('auth.field.countHint') }}</p>
          </template>
          <!-- 自定义授权码输入默认可见：选"自定义"时才参与校验与提交 -->
          <van-field
            v-model="state.genForm.custom"
            :label="t('auth.field.custom')"
            :placeholder="t('auth.field.customPlaceholder')"
            :error-message="state.genFieldErrors.custom"
            maxlength="40"
            class="u-mono"
            clearable
            @update:model-value="normalizeGenCustom"
          />
          <p
            class="mform__hint"
            :class="state.genCustomError ? 'mform__hint--bad' : 'mform__hint--ok'"
          >
            {{ state.genCustomHint }}
          </p>
        </van-cell-group>

        <p class="mform__sec">{{ t('auth.field.sectionBasic') }}</p>
        <van-cell-group inset>
          <van-field
            v-model="state.genForm.name"
            :label="t('auth.field.name')"
            :placeholder="t('auth.code.namePlaceholder')"
            :error-message="state.genFieldErrors.name"
            required
            clearable
            maxlength="128"
          />
          <van-field
            v-model="state.genForm.remark"
            :label="t('auth.field.remark')"
            type="textarea"
            rows="2"
            autosize
            maxlength="255"
          />
        </van-cell-group>

        <p class="mform__sec">{{ t('auth.field.sectionLimits') }}</p>
        <van-cell-group inset>
          <van-field
            :model-value="durationText"
            :label="t('auth.field.duration')"
            :error-message="state.genFieldErrors.customMinutes"
            readonly
            is-link
            @click="durPickOpen = true"
          />
          <van-field
            v-if="state.genForm.durationPreset === 0"
            v-model="state.genForm.customMinutes"
            :label="t('auth.field.durationCustomMinutes')"
            type="digit"
            maxlength="7"
          />
          <van-field
            :model-value="state.genForm.start_at"
            :label="t('auth.field.startAt')"
            :placeholder="t('auth.field.pickTime')"
            readonly
            is-link
            @click="pickTarget = 'genStart'"
          />
          <van-field
            :model-value="state.genForm.expire_at"
            :label="t('auth.field.expireAt')"
            :placeholder="t('auth.field.pickTime')"
            readonly
            is-link
            @click="pickTarget = 'genExpire'"
          />
          <van-field
            v-model="state.genForm.max_usage"
            :label="t('auth.field.maxUsage')"
            type="digit"
            maxlength="9"
          />
          <van-field
            v-model="state.genForm.max_concurrent"
            :label="t('auth.field.maxConcurrent')"
            type="digit"
            maxlength="9"
          />
        </van-cell-group>
        <p class="mform__hint">
          {{ t('auth.field.zeroUnlimited') }} · {{ t('auth.field.durationHint') }}
        </p>

        <p class="mform__sec">{{ t('auth.field.apps') }}</p>
        <div class="mform__apps">
          <AppPicker v-model="state.genForm.app_ids" :groups="state.appGroups" />
        </div>
        <van-cell-group inset>
          <van-cell :title="t('auth.field.enableNow')">
            <template #right-icon>
              <van-switch v-model="state.genForm.enable_now" size="22px" />
            </template>
          </van-cell>
        </van-cell-group>
        <p v-if="state.genError" class="mform__error" role="alert">{{ state.genError }}</p>
      </div>
    </FormSheet>

    <!-- 明文结果（不可点遮罩关闭） -->
    <CodeRevealSheet
      v-model:show="state.revealOpen"
      :codes="state.revealCodes"
      :kind="state.revealKind"
      :name="state.revealName"
      :valid-until="state.revealValidUntil"
      :concurrent="state.revealConcurrent"
      :duration="state.revealDuration"
      :regenerable="state.revealRegenerable"
      :regenerating="state.revealRegenerating"
      @regenerate="state.regenerate()"
    />

    <!-- 编辑 -->
    <FormSheet
      v-model="state.editOpen"
      :title="t('auth.code.edit')"
      :saving="state.editSaving"
      @submit="state.submitEdit()"
    >
      <div class="mform">
        <van-cell-group inset>
          <van-field
            v-model="state.editForm.name"
            :label="t('auth.field.name')"
            :error-message="state.editFieldErrors.name"
            required
            clearable
            maxlength="128"
          />
          <van-field
            v-model="state.editForm.remark"
            :label="t('auth.field.remark')"
            type="textarea"
            rows="2"
            autosize
            maxlength="255"
          />
          <van-field
            :model-value="state.editForm.start_at"
            :label="t('auth.field.startAt')"
            :placeholder="t('auth.field.pickTime')"
            readonly
            is-link
            @click="pickTarget = 'editStart'"
          />
          <van-field
            :model-value="state.editForm.expire_at"
            :label="t('auth.field.expireAt')"
            :error-message="state.editFieldErrors.expire_at"
            :placeholder="t('auth.field.pickTime')"
            readonly
            is-link
            @click="pickTarget = 'editExpire'"
          />
          <van-field
            v-model="state.editForm.max_usage"
            :label="t('auth.field.maxUsage')"
            :error-message="state.editFieldErrors.max_usage"
            type="digit"
            maxlength="9"
          />
          <van-field
            v-model="state.editForm.max_concurrent"
            :label="t('auth.field.maxConcurrent')"
            :error-message="state.editFieldErrors.max_concurrent"
            type="digit"
            maxlength="9"
          />
          <van-field
            v-model="state.editForm.session_duration_minutes"
            :label="t('auth.field.durationCustomMinutes')"
            :error-message="state.editFieldErrors.session_duration_minutes"
            type="digit"
            maxlength="7"
          />
        </van-cell-group>
        <p class="mform__hint">{{ t('auth.field.durationEditHint') }}</p>
        <p v-if="state.editError" class="mform__error" role="alert">{{ state.editError }}</p>
      </div>
    </FormSheet>

    <!-- 延期 -->
    <FormSheet
      v-model="state.extendOpen"
      :title="state.extendTitle"
      :saving="state.extendSaving"
      @submit="state.submitExtend()"
    >
      <div class="mform">
        <van-cell-group inset>
          <van-field
            :model-value="state.extendForm.expire_at"
            :label="t('auth.field.expireAt')"
            :placeholder="t('auth.field.pickTime')"
            :error-message="state.extendFieldErrors.expire_at"
            readonly
            is-link
            @click="pickTarget = 'extend'"
          />
        </van-cell-group>
        <p class="mform__hint">{{ t('auth.code.extendHint') }}</p>
      </div>
    </FormSheet>

    <!-- 重新签发 -->
    <FormSheet
      v-model="state.reissueOpen"
      :title="t('auth.code.reissueTitle')"
      :saving="state.reissueSaving"
      :submit-text="t('auth.code.reissueNow')"
      @submit="state.submitReissue()"
    >
      <div class="mform">
        <van-cell-group inset>
          <van-field :label="t('auth.field.kind')">
            <template #input>
              <van-radio-group v-model="state.reissueForm.kind" direction="horizontal">
                <van-radio name="generated">{{ t('common.status.kind.generated') }}</van-radio>
                <van-radio name="custom">{{ t('common.status.kind.custom') }}</van-radio>
              </van-radio-group>
            </template>
          </van-field>
          <van-field
            v-if="state.reissueForm.kind === 'custom'"
            v-model="state.reissueForm.code"
            :label="t('auth.field.custom')"
            :placeholder="t('auth.field.customPlaceholder')"
            :error-message="state.reissueFieldErrors.code"
            maxlength="40"
            class="u-mono"
            clearable
            @update:model-value="normalizeReissueCode"
          />
        </van-cell-group>
        <p
          v-if="!state.reissueFieldErrors.code"
          class="mform__hint"
          :class="
            state.reissueForm.kind === 'custom' && state.reissueCustomError
              ? 'mform__hint--bad'
              : ''
          "
        >
          {{
            state.reissueForm.kind === 'custom' && state.reissueCustomError
              ? t(state.reissueCustomError)
              : t('auth.code.reissueHint')
          }}
        </p>
        <p v-if="state.reissueError" class="mform__error" role="alert">{{ state.reissueError }}</p>
      </div>
    </FormSheet>

    <!-- 会话列表 -->
    <DetailSheet
      v-model="state.sessOpen"
      :title="t('auth.code.sessions')"
      :subtitle="state.sessCode?.name"
    >
      <div class="msess">
        <van-dropdown-menu class="msess__toggle">
          <van-dropdown-item
            :model-value="state.sessStatus"
            :options="[
              {text: t('auth.code.sessActive'), value: 'active'},
              {text: t('auth.code.sessAll'), value: 'all'},
            ]"
            @change="state.setSessStatus($event as 'active' | 'all')"
          />
        </van-dropdown-menu>

        <div v-if="state.sessError" class="msess__error" role="alert">
          <span>{{ state.sessError }}</span>
          <van-button size="small" plain @click="state.setSessStatus(state.sessStatus)">
            {{ t('common.retry') }}
          </van-button>
        </div>

        <van-empty
          v-else-if="!state.sessLoading && state.sessRows.length === 0"
          :description="t('common.noData')"
        />

        <div v-for="row in state.sessRows" :key="row.id" class="msess__row">
          <div class="msess__head">
            <code class="u-mono">{{ row.ip }}</code>
            <StatusTag v-bind="sessStatusProps(row)" />
          </div>
          <div class="msess__fields">
            <span class="wide">
              <i>{{ t('auth.code.col.device') }}</i>
              <b>{{ row.device }}</b>
            </span>
            <span>
              <i>{{ t('auth.code.col.loginAt') }}</i>
              <b>{{ formatDateTime(row.created_at) }}</b>
            </span>
            <span>
              <i>{{ t('auth.code.col.lastSeen') }}</i>
              <b>{{ formatDateTime(row.last_seen_at) }}</b>
            </span>
            <span>
              <i>{{ t('auth.code.col.expiresAt') }}</i>
              <b>{{ formatDateTime(row.expires_at) }}</b>
            </span>
            <span v-if="row.end_reason">
              <i>{{ t('auth.code.col.endReason') }}</i>
              <b><StatusTag v-bind="endReasonProps(row)" /></b>
            </span>
          </div>
          <div v-if="state.canRevoke && row.status === 'active'" class="msess__acts">
            <van-button size="small" plain type="danger" @click="state.revokeOne(row)">
              {{ t('auth.code.kickNow') }}
            </van-button>
          </div>
        </div>
        <div class="msess__bottom" />
      </div>
    </DetailSheet>

    <!-- 会话时长快捷档 -->
    <van-popup :show="durPickOpen" position="bottom" round>
      <van-picker
        :columns="durColumns"
        :title="t('auth.field.duration')"
        :confirm-button-text="t('common.confirm')"
        :cancel-button-text="t('common.cancel')"
        @confirm="onDurPick"
        @cancel="durPickOpen = false"
      />
    </van-popup>

    <!-- 日期时间选择 -->
    <DateTimePick
      :show="pickShow"
      :title="pickTitle"
      :value="pickValue"
      :clearable="pickClearable"
      @confirm="onPickConfirm"
      @update:show="pickShow = $event"
    />
  </div>
</template>

<style scoped lang="scss">
.mcode {
  &__tools {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: end;
    padding: 4px 16px 8px;
    border-bottom: 1px solid #eef0f8;
    background: #fff;

    :deep(.van-button) {
      height: 40px;
      padding: 0 16px;
    }
  }

  &__card {
    margin: 10px 16px 0;
    padding: 12px 12px 0;
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 93%);
    box-shadow:
      0 1px 2px rgb(16 24 40 / 4%),
      0 14px 30px -26px rgb(76 81 191 / 50%);
  }

  &__top {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content max-content;
    align-items: center;
    gap: 8px;
  }

  &__text {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 15px;
      font-weight: 700;
      white-space: nowrap;
      text-overflow: ellipsis;
    }

    i {
      font-size: 12.5px;
      color: var(--u-text-3);
    }
  }

  &__fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 12px;
    margin-top: 8px;

    > span {
      display: grid;
      grid-template-columns: max-content minmax(0, 1fr);
      gap: 6px;
      min-width: 0;
      font-size: 12.5px;
    }

    > span.wide {
      grid-column: 1 / -1;
    }

    i {
      font-style: normal;
      color: var(--u-text-3);
      white-space: nowrap;
    }

    b {
      min-width: 0;
      font-weight: 600;
      color: var(--u-text-2);
      overflow-wrap: anywhere;
    }
  }

  &__acts {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    justify-content: end;
    gap: 8px;
    margin-top: 10px;
    padding: 10px 0;
    border-top: 1px dashed #e8ebf5;

    :deep(.van-button) {
      height: 40px;
      padding: 0 14px;
    }
  }
}

.mform {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  padding-bottom: 8px;

  &__sec {
    margin: 8px 16px 6px;
    font-size: 13px;
    font-weight: 700;
    color: var(--u-text-3);
  }

  &__hint {
    margin: 6px 32px 0;
    font-size: 12px;
    line-height: 1.6;
    color: var(--u-text-3);

    &--ok {
      color: #15803d;
    }

    &--bad {
      color: #be123c;
    }
  }

  &__apps {
    padding: 0 4px;
  }

  &__error {
    margin: 10px 16px 0;
    font-size: 13px;
    color: var(--u-danger);
  }
}

.msess {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;

  &__toggle {
    margin: 0 -16px 4px;
    border-bottom: 1px solid #f1f2f8;
  }

  &__error {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 12px;
    padding: 12px;
    border: 1px solid #fbc9d3;
    border-radius: 12px;
    font-size: 13px;
    color: #be123c;
    background: #fff3f4;
  }

  &__row {
    padding: 10px 12px;
    border: 1px solid #eef0f8;
    border-radius: 12px;
    background: #fafbff;
  }

  &__head {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
  }

  &__fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 5px 12px;
    margin-top: 8px;

    > span {
      display: grid;
      grid-template-columns: max-content minmax(0, 1fr);
      gap: 6px;
      min-width: 0;
      font-size: 12px;
    }

    > span.wide {
      grid-column: 1 / -1;
    }

    i {
      font-style: normal;
      color: var(--u-text-3);
      white-space: nowrap;
    }

    b {
      min-width: 0;
      font-weight: 600;
      color: var(--u-text-2);
      overflow-wrap: anywhere;
    }
  }

  &__acts {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: end;
    margin-top: 8px;

    :deep(.van-button) {
      height: 40px;
      padding: 0 16px;
    }
  }

  &__bottom {
    height: 4px;
  }
}
</style>
