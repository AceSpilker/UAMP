<!-- 授权使用记录（手机，Vant）：CardList 卡片列表，只读。时间范围必填（默认最近 24 小时），
     点"时间范围"从底部弹出快捷选项（最近 1 小时 / 24 小时 / 7 天 / 30 天 / 自定义）；工具栏可导出 CSV。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import CardList from '@/components/mobile/CardList/CardList.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import DateTimePick from '../code/components/DateTimePickMobile.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {AuthUsagePageState} from './useAuthUsage'
import type {AuthUsage} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AuthUsagePageState>()
const {t} = useI18n()
const state = useViewProps(props)

/* ---------- 检索区 ---------- */

const resultFilterOptions = computed(() => [
  {text: t('auth.usage.resultAll'), value: ''},
  ...state.resultOptions.map((o) => ({text: o.label, value: o.value})),
])

const reasonFilterOptions = computed(() => [
  {text: t('auth.usage.reasonAll'), value: ''},
  ...state.reasonOptions.map((o) => ({text: o.label, value: o.value})),
])

/* ---------- 时间范围：快捷选项 + 自定义（日期时间选择弹层复用授权码页的组件） ---------- */

interface RangeAction {
  name: string
  hours: number // 0 = 自定义
}

const rangeSheetOpen = ref(false)
const rangeActions = computed<RangeAction[]>(() => [
  ...state.quickRanges.map((r) => ({name: r.label, hours: r.hours})),
  {name: t('auth.usage.quick.custom'), hours: 0},
])

function onRangeSelect(action: RangeAction) {
  rangeSheetOpen.value = false
  if (action.hours > 0) {
    state.setQuickRange(action.hours)
    return
  }
  // 自定义：先选开始时间，确定后接着选结束时间
  pickTarget.value = 'start'
}

const pickTarget = ref<'start' | 'end' | null>(null)
const pickShow = computed({
  get: () => pickTarget.value !== null,
  set: (value: boolean) => {
    if (!value) pickTarget.value = null
  },
})
const pickTitle = computed(() =>
  pickTarget.value === 'start' ? t('common.time.start') : t('common.time.end'),
)
const pickValue = computed(() =>
  pickTarget.value === 'start' ? state.query.start_time : state.query.end_time,
)

function onPickConfirm(value: string) {
  const target = pickTarget.value
  pickTarget.value = null
  if (target === null) return
  if (target === 'start') {
    state.query.start_time = value
    if (!state.query.end_time) {
      // 还没有结束时间：继续选
      pickTarget.value = 'end'
      return
    }
  } else {
    state.query.end_time = value
  }
  void state.search()
}

/* ---------- 卡片说明文字 ---------- */

function resultProps(row: AuthUsage) {
  return statusProps('result', row.result)
}

function sessionText(row: AuthUsage): string {
  if (!row.session_id) return '—'
  const from = row.session_started_at ? formatDateTime(row.session_started_at) : '—'
  const to = row.session_ended_at ? formatDateTime(row.session_ended_at) : '—'
  return `${row.session_id} · ${from} ~ ${to}`
}
</script>

<template>
  <div class="musage">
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
          :placeholder="t('auth.usage.searchPlaceholder')"
          @search="state.search()"
          @clear="state.search()"
        />
        <van-dropdown-menu>
          <van-dropdown-item
            v-model="state.query.result"
            :options="resultFilterOptions"
            @change="state.search()"
          />
          <van-dropdown-item
            v-model="state.query.reason"
            :options="reasonFilterOptions"
            @change="state.search()"
          />
        </van-dropdown-menu>
        <!-- 时间范围：必填；点开底部快捷选项 -->
        <button
          type="button"
          class="musage__range"
          :class="{'musage__range--empty': !state.rangeOk}"
          @click="rangeSheetOpen = true"
        >
          <van-icon name="clock-o" aria-hidden="true" />
          <span class="musage__range-text">{{ state.rangeText }}</span>
          <van-icon name="arrow-down" aria-hidden="true" />
        </button>
        <div v-if="state.canExport" class="musage__tools">
          <van-button
            size="small"
            plain
            icon="down"
            :loading="state.exporting"
            :disabled="!state.rangeOk"
            @click="state.exportCsv()"
          >
            {{ t('auth.usage.exportCsv') }}
          </van-button>
        </div>
      </template>

      <article v-for="row in state.rows" :key="row.id" class="musage__card">
        <div class="musage__top">
          <div class="musage__text">
            <b>{{ row.code_name || '—' }}</b>
            <i class="u-mono">{{ row.code_hint }}</i>
          </div>
          <StatusTag v-bind="resultProps(row)" />
        </div>
        <div class="musage__fields">
          <span>
            <i>{{ t('auth.usage.col.time') }}</i>
            <b>{{ formatDateTime(row.created_at) }}</b>
          </span>
          <span>
            <i>{{ t('auth.usage.col.ip') }}</i>
            <b class="u-mono">{{ row.ip }}</b>
          </span>
          <span v-if="row.reason !== null" class="wide">
            <i>{{ t('auth.usage.col.reason') }}</i>
            <b class="musage__reason">{{ state.reasonText(row.reason) }}</b>
          </span>
          <span class="wide">
            <i>{{ t('auth.usage.col.device') }}</i>
            <b>{{ row.device || '—' }}</b>
          </span>
          <span class="wide">
            <i>{{ t('auth.usage.col.session') }}</i>
            <b class="u-mono">{{ sessionText(row) }}</b>
          </span>
        </div>
      </article>
    </CardList>

    <!-- 时间范围快捷选项 -->
    <van-action-sheet
      :show="rangeSheetOpen"
      :actions="rangeActions"
      close-on-click-action
      :cancel-text="t('common.cancel')"
      @select="onRangeSelect"
      @update:show="rangeSheetOpen = $event"
    />

    <!-- 自定义时间范围：复用授权码页的日期时间弹层 -->
    <DateTimePick
      :show="pickShow"
      :title="pickTitle"
      :value="pickValue"
      @confirm="onPickConfirm"
      @update:show="pickShow = $event"
    />
  </div>
</template>

<style scoped lang="scss">
.musage {
  &__range {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    width: 100%;
    padding: 10px 16px;
    border: 0;
    border-top: 1px solid #f1f2f8;
    font: inherit;
    font-size: 14px;
    color: var(--u-text-2);
    background: #fff;
    cursor: pointer;

    &--empty {
      color: #b45309;
    }
  }

  &__range-text {
    overflow: hidden;
    text-align: left;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__tools {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: end;
    padding: 4px 16px 8px;
    border-top: 1px solid #f1f2f8;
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
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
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

  &__reason {
    color: #be123c;
  }
}
</style>
