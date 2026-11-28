<!-- 访问日志（手机，Vant）：检索区固定（应用 / 方法 / 结果下拉 + 时间范围动作面板 + 组合搜索框），记录卡片上拉加载；自定义时间范围从底部弹出 -->
<script setup lang="ts">
import {computed, ref, watch} from 'vue'
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import CardList from '@/components/mobile/CardList/CardList.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import {beijingNow} from '@/utils/time'
import type {AccessLogPageState} from './useAccessLog'

defineOptions({inheritAttrs: false})
const props = defineProps<AccessLogPageState>()
const {t} = useI18n()
const state = useViewProps(props)

// van-dropdown-item / van-action-sheet 的选项是 {text, ...} 形状，在这里换名
const appDropdown = computed(() => [
  {text: t('monitor.accessLog.appAll'), value: ''},
  ...state.appOptions.map((item) => ({text: item.label, value: item.value})),
])
const methodDropdown = computed(() => [
  {text: t('monitor.accessLog.methodAll'), value: ''},
  ...state.methodOptions.map((item) => ({text: item.label, value: item.value})),
])
const resultDropdown = computed(() =>
  state.resultOptions.map((item) => ({text: item.label, value: item.value})),
)
const rangeActions = computed(() => [
  ...state.presetOptions
    .filter((item) => item.value !== 'custom')
    .map((item) => ({name: item.label, preset: item.value})),
  {name: t('monitor.accessLog.presetCustom'), preset: 'custom'},
])

// ---- 自定义时间范围：两组滚轮选择（开始 / 结束），弹层里一个确认按钮 ----
const CUSTOM_MIN = new Date(new Date().getFullYear() - 2, 0, 1)
const CUSTOM_MAX = new Date(new Date().getFullYear() + 1, 11, 31)

function partsOf(value: string): string[] {
  const matched = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2})(?::(\d{2}))?$/.exec(value)
  if (matched) {
    return [matched[1], matched[2], matched[3], matched[4], matched[5], matched[6] ?? '00']
  }
  const now = beijingNow().format('YYYY-MM-DD HH:mm:ss')
  return now.split(/[- :]/)
}

const startParts = ref<string[]>(partsOf(''))
const endParts = ref<string[]>(partsOf(''))

watch(
  () => state.customOpen,
  (open) => {
    if (open) {
      startParts.value = partsOf(state.query.start_time)
      endParts.value = partsOf(state.query.end_time || state.query.start_time)
    }
  },
)

const textOf = (parts: string[]) =>
  `${parts[0]}-${parts[1]}-${parts[2]} ${parts[3]}:${parts[4]}:${parts[5] ?? '00'}`

function confirmCustom() {
  state.applyCustomRange(textOf(startParts.value), textOf(endParts.value))
}
</script>

<template>
  <div class="alogm">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="state.finished"
      :empty="state.rows.length === 0 && !state.error"
      :error="state.error"
      @refresh="state.refresh()"
      @load="state.load()"
    >
      <template #search>
        <div class="alogm__search">
          <van-dropdown-menu>
            <van-dropdown-item v-model="state.query.application_id" :options="appDropdown" />
            <van-dropdown-item v-model="state.query.method" :options="methodDropdown" />
            <van-dropdown-item v-model="state.query.result" :options="resultDropdown" />
          </van-dropdown-menu>
          <!-- 时间范围：必填。点开是快捷项动作面板，"自定义"再进滚轮选择 -->
          <div class="alogm__range-row">
            <button
              type="button"
              class="alogm__range"
              :class="{'alogm__range--invalid': state.timeInvalid}"
              @click="state.rangeOpen = true"
            >
              <van-icon name="clock-o" aria-hidden="true" />
              <span class="alogm__range-text">{{ state.timeRangeText }}</span>
              <van-icon name="arrow-down" aria-hidden="true" />
            </button>
            <van-button
              size="small"
              plain
              icon="down"
              :loading="state.exporting"
              :disabled="!state.canExport"
              @click="state.doExport()"
            >
              {{ t('common.export') }}
            </van-button>
          </div>
          <p v-if="state.timeInvalid" class="alogm__warn">
            {{ t('monitor.accessLog.timeRequired') }}
          </p>
          <van-search
            v-model="state.mobileKw"
            shape="round"
            :placeholder="t('monitor.accessLog.kwPlaceholder')"
            @search="state.mobileSearch()"
            @clear="state.mobileSearch()"
          />
          <p class="alogm__delay">{{ t('monitor.accessLog.hintDelay') }}</p>
        </div>
      </template>

      <!-- 记录卡片 -->
      <div v-for="row in state.rows" :key="row.id" class="alogm__item">
        <div class="alogm__top">
          <span class="alogm__req u-mono">{{ row.method }} {{ row.path }}</span>
          <StatusTag v-bind="statusProps('accessResult', row.result)" />
        </div>
        <div class="alogm__fields">
          <span class="alogm__wide">
            <i>{{ t('monitor.field.time') }}</i>
            <b class="u-mono">{{ formatDateTime(row.request_time, true) }}</b>
          </span>
          <span>
            <i>{{ t('monitor.field.app') }}</i>
            <b class="u-mono">{{ row.app_code ?? '—' }}</b>
          </span>
          <span>
            <i>{{ t('monitor.field.statusCode') }}</i>
            <b
              ><StatusTag
                :tone="state.statusTone(row.status_code)"
                :label="String(row.status_code)"
            /></b>
          </span>
          <span>
            <i>{{ t('monitor.field.latency') }}</i>
            <b class="u-mono">{{ t('common.ms', {n: row.request_ms}) }}</b>
          </span>
          <span>
            <i>{{ t('monitor.field.ip') }}</i>
            <b class="u-mono">{{ row.ip }}</b>
          </span>
          <span>
            <i>{{ t('monitor.field.session') }}</i>
            <b>
              <button
                v-if="row.session_id"
                type="button"
                class="alogm__session u-mono"
                @click="state.applySession(row.session_id)"
              >
                {{ row.session_id }}
              </button>
              <span v-else class="u-mono">—</span>
            </b>
          </span>
          <span>
            <i>{{ t('monitor.field.code') }}</i>
            <b class="u-mono">{{ row.code_id ?? '—' }}</b>
          </span>
        </div>
      </div>
    </CardList>

    <!-- 时间范围快捷项 -->
    <van-action-sheet
      :show="state.rangeOpen"
      :actions="rangeActions"
      :cancel-text="t('common.cancel')"
      close-on-popstate
      @select="state.pickRange($event)"
      @cancel="state.rangeOpen = false"
      @update:show="state.rangeOpen = $event"
    />

    <!-- 自定义时间范围 -->
    <van-popup
      :show="state.customOpen"
      position="bottom"
      round
      class="alogm__custom"
      :style="{maxHeight: '94%'}"
      @update:show="state.customOpen = $event"
    >
      <div class="alogm__custom-head">{{ t('monitor.accessLog.customTitle') }}</div>
      <div class="alogm__custom-body">
        <p class="alogm__custom-label">{{ t('monitor.accessLog.customStart') }}</p>
        <van-date-picker
          v-model="startParts"
          type="datetime"
          :min-date="CUSTOM_MIN"
          :max-date="CUSTOM_MAX"
          :show-toolbar="false"
        />
        <p class="alogm__custom-label">{{ t('monitor.accessLog.customEnd') }}</p>
        <van-date-picker
          v-model="endParts"
          type="datetime"
          :min-date="CUSTOM_MIN"
          :max-date="CUSTOM_MAX"
          :show-toolbar="false"
        />
      </div>
      <div class="alogm__custom-foot">
        <van-button block type="primary" @click="confirmCustom">
          {{ t('monitor.accessLog.customConfirm') }}
        </van-button>
      </div>
    </van-popup>
  </div>
</template>

<style scoped lang="scss">
.alogm {
  min-width: 0;
  height: 100%;

  &__search {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    padding-bottom: 4px;
  }

  &__range-row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    padding: 8px 16px 0;
  }

  &__range {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    height: 40px; // 触控目标不小于 40px
    padding: 0 12px;
    border: 1px solid var(--u-border);
    border-radius: 10px;
    font: inherit;
    font-size: 13.5px;
    color: var(--u-text-2);
    background: #fff;
    cursor: pointer;

    &--invalid {
      border-color: #f59e0b;
      color: #b45309;
    }
  }

  &__range-text {
    overflow: hidden;
    text-align: left;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__warn {
    margin: 0;
    padding: 6px 16px 0;
    font-size: 12.5px;
    color: #b45309;
  }

  &__delay {
    margin: 0;
    padding: 0 16px 4px;
    font-size: 11.5px;
    color: var(--u-text-3);
  }

  &__item {
    margin: 8px 16px 0;
    padding: 12px 12px 2px;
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

  &__req {
    min-width: 0;
    overflow: hidden;
    font-size: 13px;
    font-weight: 650;
    color: var(--u-text-1);
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 12px;
    margin: 8px 0 10px;

    span {
      display: grid;
      grid-template-columns: max-content minmax(0, 1fr);
      align-items: center;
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

  &__session {
    display: inline-block;
    max-width: 100%;
    padding: 0;
    border: 0;
    font: inherit;
    font-size: 12px;
    color: var(--u-primary);
    text-align: left;
    text-decoration: underline dotted;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
    background: none;
    cursor: pointer;
  }

  &__custom {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr) auto; // 标题 + 滚轮区 + 确认按钮
    overflow: hidden;
  }

  &__custom-head {
    padding: 16px 16px 6px;
    font-size: 16px;
    font-weight: 800;
    text-align: center;
  }

  &__custom-body {
    min-height: 0;
    overflow: auto;
    overscroll-behavior: contain; // 弹层内滚动到头不带动页面
  }

  &__custom-label {
    margin: 0;
    padding: 10px 16px 0;
    font-size: 12.5px;
    color: var(--u-text-3);
  }

  &__custom-foot {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    padding: 12px 16px calc(14px + env(safe-area-inset-bottom));
    border-top: 1px solid #eef0f8;

    :deep(.van-button) {
      height: 44px; // 主要操作 44px
    }
  }
}
</style>
