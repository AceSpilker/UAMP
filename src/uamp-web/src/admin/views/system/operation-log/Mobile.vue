<!-- 操作日志（手机，Vant）：检索区固定（模块 / 结果下拉 + 时间范围动作面板 + 关键字），记录卡片；详情从底部弹出。只读。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import CardList from '@/components/mobile/CardList/CardList.vue'
import DetailSheet from '@/components/mobile/DetailSheet/DetailSheet.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import {beijingNow} from '@/utils/time'
import type {OperationLogPageState} from './useOperationLog'

defineOptions({inheritAttrs: false})
const props = defineProps<OperationLogPageState>()
const {t} = useI18n()
const state = useViewProps(props)

// van-dropdown-item / van-action-sheet 的选项是 {text, ...} 形状
const moduleDropdown = computed(() =>
  state.moduleOptions.map((item) => ({text: item.label, value: item.value})),
)
const resultDropdown = computed(() =>
  state.resultOptions.map((item) => ({text: item.label, value: item.value})),
)
const rangeActions = computed(() =>
  state.presetOptions.map((item) => ({name: item.label, preset: item.value})),
)

// ---- 自定义时间范围：两组滚轮选择 ----
const CUSTOM_MIN = new Date(new Date().getFullYear() - 2, 0, 1)
const CUSTOM_MAX = new Date(new Date().getFullYear() + 1, 11, 31)

function partsOf(value: string): string[] {
  const matched = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})(?::(\d{2}))?$/.exec(value)
  if (matched) {
    return [matched[1], matched[2], matched[3], matched[4], matched[5], matched[6] ?? '00']
  }
  // 没有起始时间：按北京时间的"现在"铺默认值
  return beijingNow().format('YYYY-MM-DD HH:mm:ss').split(/[- :]/)
}

const startParts = ref<string[]>([])
const endParts = ref<string[]>([])
const customOpen = ref(false)

/** 动作面板选中：自定义项先弹出滚轮选择，其余交给页面统一处理 */
function onPickRange(action: unknown) {
  state.pickRange(action)
  const preset = (action as {preset?: string} | null)?.preset
  if (preset === 'custom') openCustom()
}

function openCustom() {
  startParts.value = partsOf(state.query.start_time)
  endParts.value = partsOf(state.query.end_time || state.query.start_time)
  customOpen.value = true
}

const textOf = (parts: string[]) =>
  parts.length >= 5 ? `${parts[0]}-${parts[1]}-${parts[2]} ${parts[3]}:${parts[4]}:00` : ''

function confirmCustom() {
  const start = textOf(startParts.value)
  const end = textOf(endParts.value)
  if (!start || !end) return
  state.applyCustomRange(start, end)
  customOpen.value = false
}

/** 操作（action）这类低频筛选收进"更多筛选" */
const moreOpen = ref(false)
const moreAction = computed({
  get: () => state.query.action,
  set: (value: string) => {
    state.query.action = value
  },
})

/** 详情里的脱敏参数：格式化成 JSON 文本 */
const paramsText = computed(() => {
  const params = state.detail?.params
  if (params === null || params === undefined) return null
  return typeof params === 'string' ? params : JSON.stringify(params, null, 2)
})
</script>

<template>
  <div class="oplm">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="state.finished"
      :empty="state.rows.length === 0 && !state.error"
      :error="state.error"
      @refresh="state.refresh()"
      @load="state.loadMore()"
    >
      <template #search>
        <div class="oplm__search">
          <van-dropdown-menu>
            <van-dropdown-item v-model="state.query.module" :options="moduleDropdown" />
            <van-dropdown-item v-model="state.query.result" :options="resultDropdown" />
          </van-dropdown-menu>
          <div class="oplm__range-row">
            <button type="button" class="oplm__range" @click="state.rangeOpen = true">
              <van-icon name="clock-o" aria-hidden="true" />
              <span class="oplm__range-text">{{ state.timeRangeText }}</span>
              <van-icon name="arrow-down" aria-hidden="true" />
            </button>
            <button type="button" class="oplm__more" @click="moreOpen = true">
              <span>{{ t('system.operationLog.moreFilters') }}</span>
              <van-icon name="filter-o" aria-hidden="true" />
            </button>
          </div>
          <van-search
            v-model="state.query.keyword"
            shape="round"
            :placeholder="t('system.operationLog.kwPlaceholder')"
            @search="state.search()"
            @clear="state.search()"
          />
        </div>
      </template>

      <!-- 记录卡片 -->
      <div v-for="row in state.rows" :key="row.id" class="oplm__item">
        <div class="oplm__top">
          <span class="oplm__title">
            <b
              ><span class="u-mono">{{ row.action }}</span></b
            >
            <i class="u-mono">{{ formatDateTime(row.created_at, true) }}</i>
          </span>
          <StatusTag v-bind="statusProps('result', row.result)" />
        </div>
        <div class="oplm__fields">
          <span>
            <i>{{ t('system.operationLog.col.admin') }}</i>
            <b>{{ state.adminText(row) }}</b>
          </span>
          <span>
            <i>{{ t('system.operationLog.col.module') }}</i>
            <b>{{ state.moduleLabel(row.module) }}</b>
          </span>
          <span class="oplm__wide">
            <i>{{ t('system.operationLog.col.desc') }}</i>
            <b>{{ row.description || '—' }}</b>
          </span>
        </div>
        <div class="oplm__acts">
          <van-button size="small" plain type="primary" @click="state.openDetail(row)">
            {{ t('system.operationLog.viewDetail') }}
          </van-button>
        </div>
      </div>
    </CardList>

    <!-- 时间范围快捷项 -->
    <van-action-sheet
      :show="state.rangeOpen"
      :actions="rangeActions"
      :cancel-text="t('common.cancel')"
      close-on-popstate
      @select="onPickRange($event)"
      @cancel="state.rangeOpen = false"
      @update:show="state.rangeOpen = $event"
    />

    <!-- 自定义时间范围 -->
    <van-popup
      :show="customOpen"
      position="bottom"
      round
      class="oplm__custom"
      :style="{maxHeight: '94%'}"
      @update:show="customOpen = $event"
    >
      <div class="oplm__custom-head">{{ t('monitor.accessLog.customTitle') }}</div>
      <div class="oplm__custom-body">
        <p class="oplm__custom-label">{{ t('monitor.accessLog.customStart') }}</p>
        <van-date-picker
          v-model="startParts"
          type="datetime"
          :min-date="CUSTOM_MIN"
          :max-date="CUSTOM_MAX"
          :show-toolbar="false"
        />
        <p class="oplm__custom-label">{{ t('monitor.accessLog.customEnd') }}</p>
        <van-date-picker
          v-model="endParts"
          type="datetime"
          :min-date="CUSTOM_MIN"
          :max-date="CUSTOM_MAX"
          :show-toolbar="false"
        />
      </div>
      <div class="oplm__custom-foot">
        <van-button block type="primary" @click="confirmCustom">
          {{ t('monitor.accessLog.customConfirm') }}
        </van-button>
      </div>
    </van-popup>

    <!-- 更多筛选：操作（action） -->
    <van-popup
      :show="moreOpen"
      position="bottom"
      round
      class="oplm__more-pop"
      @update:show="moreOpen = $event"
    >
      <div class="oplm__more-head">{{ t('system.operationLog.moreFilters') }}</div>
      <van-cell-group inset>
        <van-field
          v-model="moreAction"
          clearable
          :label="t('system.operationLog.col.action')"
          :placeholder="t('system.operationLog.actionPlaceholder')"
        />
      </van-cell-group>
      <div class="oplm__more-foot">
        <van-button
          block
          type="primary"
          @click="
            () => {
              moreOpen = false
              state.search()
            }
          "
        >
          {{ t('common.search') }}
        </van-button>
      </div>
    </van-popup>

    <!-- 操作详情：底部弹层（图 62） -->
    <DetailSheet
      v-model="state.detailOpen"
      :title="t('system.operationLog.detail.title')"
      :subtitle="state.detail?.action ?? ''"
    >
      <template v-if="state.detail">
        <van-cell-group inset class="oplm__kv">
          <van-cell :title="t('system.operationLog.col.time')">
            <template #value
              ><span class="u-mono">{{
                formatDateTime(state.detail.created_at, true)
              }}</span></template
            >
          </van-cell>
          <van-cell :title="t('system.operationLog.col.admin')">
            <template #value>{{ state.adminText(state.detail) }}</template>
          </van-cell>
          <van-cell :title="t('system.operationLog.col.module')">
            <template #value>{{ state.moduleLabel(state.detail.module) }}</template>
          </van-cell>
          <van-cell :title="t('system.operationLog.col.action')">
            <template #value
              ><span class="u-mono">{{ state.detail.action }}</span></template
            >
          </van-cell>
          <van-cell :title="t('system.operationLog.col.target')">
            <template #value
              ><span class="u-mono">{{ state.targetText(state.detail) }}</span></template
            >
          </van-cell>
          <van-cell :title="t('system.operationLog.col.result')">
            <template #value
              ><StatusTag v-bind="statusProps('result', state.detail.result)"
            /></template>
          </van-cell>
          <van-cell :title="t('system.operationLog.detail.statusCode')">
            <template #value
              ><span class="u-mono">{{ state.detail.status_code ?? '—' }}</span></template
            >
          </van-cell>
          <van-cell :title="t('system.operationLog.detail.request')">
            <template #value
              ><span class="u-mono"
                >{{ state.detail.method }} {{ state.detail.path }}</span
              ></template
            >
          </van-cell>
          <van-cell :title="t('system.operationLog.col.ip')">
            <template #value
              ><span class="u-mono">{{ state.detail.ip || '—' }}</span></template
            >
          </van-cell>
          <van-cell :title="t('system.operationLog.detail.duration')">
            <template #value
              ><span class="u-mono">{{
                t('common.ms', {n: state.detail.duration_ms ?? 0})
              }}</span></template
            >
          </van-cell>
          <van-cell :title="t('system.operationLog.detail.trace')">
            <template #value>
              <button
                v-if="state.detail.trace_id"
                type="button"
                class="oplm__trace u-mono"
                :aria-label="t('common.copy')"
                @click="state.copyTrace()"
              >
                {{ state.detail.trace_id }}
                <van-icon name="records" aria-hidden="true" />
              </button>
              <span v-else>—</span>
            </template>
          </van-cell>
        </van-cell-group>

        <template v-if="state.detail.result === 'failed'">
          <p class="oplm__sec">{{ t('system.operationLog.detail.error') }}</p>
          <p class="oplm__error">{{ state.detail.error_message || '—' }}</p>
        </template>

        <template v-if="state.detail.description">
          <p class="oplm__sec">{{ t('system.operationLog.col.desc') }}</p>
          <p class="oplm__desc">{{ state.detail.description }}</p>
        </template>

        <p class="oplm__sec">{{ t('system.operationLog.detail.params') }}</p>
        <pre v-if="paramsText" class="oplm__json u-mono"><code>{{ paramsText }}</code></pre>
        <p v-else class="oplm__no-params">{{ t('system.operationLog.detail.paramsEmpty') }}</p>
        <div class="oplm__bottom"></div>
      </template>
    </DetailSheet>
  </div>
</template>

<style scoped lang="scss">
.oplm {
  min-width: 0;
  height: 100%;

  &__search {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    padding-bottom: 4px;
  }

  &__range-row {
    display: grid;
    grid-template-columns: minmax(0, 1.4fr) minmax(0, 1fr);
    gap: 8px;
    padding: 8px 16px 0;
  }

  &__range,
  &__more {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr) max-content;
    align-items: center;
    gap: 6px;
    height: 40px; // 触控目标不小于 40px
    padding: 0 10px;
    border: 1px solid var(--u-border);
    border-radius: 10px;
    font: inherit;
    font-size: 13px;
    color: var(--u-text-2);
    background: #fff;
    cursor: pointer;
  }

  &__more {
    grid-template-columns: minmax(0, 1fr) max-content;
    justify-items: end;
  }

  &__range-text {
    overflow: hidden;
    text-align: left;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__item {
    margin: 8px 16px 0;
    padding: 12px 12px 0;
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
    align-items: start;
    gap: 8px;
  }

  &__title {
    display: grid;
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 14px;
      font-weight: 700;
      white-space: nowrap;
      text-overflow: ellipsis;
    }

    i {
      overflow: hidden;
      font-size: 11.5px;
      font-style: normal;
      color: var(--u-text-3);
      white-space: nowrap;
      text-overflow: ellipsis;
    }
  }

  &__fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 12px;
    margin: 8px 0 10px;

    span {
      display: grid;
      grid-template-columns: max-content minmax(0, 1fr);
      gap: 6px;
      min-width: 0;
      font-size: 12.5px;
    }

    i {
      font-style: normal;
      color: var(--u-text-3);
      white-space: nowrap;
    }

    b {
      min-width: 0;
      overflow: hidden;
      font-weight: 600;
      color: var(--u-text-2);
      white-space: nowrap;
      text-overflow: ellipsis;
    }
  }

  &__wide {
    grid-column: 1 / -1;
  }

  &__acts {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: minmax(0, 1fr);
    gap: 8px;
    padding: 10px 0;
    border-top: 1px dashed #e8ebf5;

    :deep(.van-button) {
      height: 40px;
    }
  }

  &__custom,
  &__more-pop {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr) auto;
    overflow: hidden;
  }

  &__custom-head,
  &__more-head {
    padding: 16px 16px 8px;
    font-size: 16px;
    font-weight: 800;
    text-align: center;
  }

  &__custom-body {
    min-height: 0;
    overflow: auto;
    overscroll-behavior: contain;
  }

  &__custom-label {
    margin: 0;
    padding: 10px 16px 0;
    font-size: 12.5px;
    color: var(--u-text-3);
  }

  &__custom-foot,
  &__more-foot {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    padding: 12px 16px calc(14px + env(safe-area-inset-bottom));
    border-top: 1px solid #eef0f8;

    :deep(.van-button) {
      height: 44px;
    }
  }

  &__more-pop {
    :deep(.van-cell-group--inset) {
      margin: 0 16px;
    }
  }

  &__kv {
    margin: 4px 12px 0;
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
  }

  &__sec {
    margin: 12px 16px 0;
    font-size: 13px;
    font-weight: 700;
    color: var(--u-text-2);
  }

  &__error {
    margin: 6px 16px 0;
    padding: 9px 12px;
    border-radius: 10px;
    font-size: 12.5px;
    line-height: 1.6;
    color: #be123c;
    background: #fff3f4;
    overflow-wrap: anywhere;
  }

  &__desc {
    margin: 6px 16px 0;
    font-size: 13px;
    line-height: 1.6;
    color: var(--u-text-2);
    overflow-wrap: anywhere;
  }

  &__json {
    margin: 6px 16px 0;
    max-height: 240px;
    padding: 10px 12px;
    overflow: auto;
    overscroll-behavior: contain;
    border: 1px solid var(--u-border);
    border-radius: 10px;
    background: #fbfcff;
    font-size: 11.5px;
    line-height: 1.7;
    color: var(--u-text-2);
  }

  &__no-params {
    margin: 6px 16px 0;
    font-size: 12.5px;
    color: var(--u-text-3);
  }

  &__trace {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 4px;
    max-width: 100%;
    padding: 0;
    border: 0;
    font: inherit;
    font-size: 12px;
    color: var(--u-primary);
    text-align: right;
    overflow-wrap: anywhere;
    background: none;
    cursor: pointer;
  }

  &__bottom {
    height: calc(8px + env(safe-area-inset-bottom));
  }
}
</style>
