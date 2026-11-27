<!-- 配置发布记录（手机，Vant）：检索区固定在上（状态下拉 + 触发方式下拉 + 时间范围），卡片列表下拉刷新、上拉加载；
     详情与版本内容从底部弹出 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import CardList from '@/components/mobile/CardList/CardList.vue'
import DetailSheet from '@/components/mobile/DetailSheet/DetailSheet.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {dictLabel, statusProps} from '@/utils/dict'
import PublishDetailMobile from './PublishDetailMobile.vue'
import type {ActionSheetAction} from 'vant'
import type {HistoryItem} from './usePublishPage'
import type {PublishPageState} from './usePublishPage'

defineOptions({inheritAttrs: false})
const props = defineProps<PublishPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** Vant 下拉项的取值字段是 text：把共用的 {label, value} 选项转成它的形状 */
const statusOpts = computed(() =>
  state.statusFilterOptions.map((o) => ({text: o.label, value: o.value})),
)
const triggerOpts = computed(() =>
  state.triggerFilterOptions.map((o) => ({text: o.label, value: o.value})),
)
const rangeOpen = ref(false)

const rangeActions = computed(() => state.rangeHoursOptions)

function onRangeSelect(action: ActionSheetAction) {
  state.pickRangeHours(String((action as {value?: string}).value ?? ''))
}

function versionLabel(row: HistoryItem): string {
  return t('common.version', {version: row.version_no})
}

/** 列表插槽里的行是宽松类型：先收敛成 HistoryItem 再交给页面逻辑 */
function asRow(row: unknown): HistoryItem {
  return row as HistoryItem
}
</script>

<template>
  <div class="pub-m">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="state.finished"
      :empty="state.rows.length === 0"
      :error="state.error"
      @refresh="state.refresh()"
      @load="state.loadMore()"
    >
      <template #search>
        <van-dropdown-menu>
          <van-dropdown-item v-model="state.query.status" :options="statusOpts" />
          <van-dropdown-item v-model="state.query.trigger_type" :options="triggerOpts" />
        </van-dropdown-menu>
        <button type="button" class="pub-m__range" @click="rangeOpen = true">
          <van-icon name="clock-o" aria-hidden="true" />
          <span>{{ state.rangeLabel }}</span>
          <van-icon name="arrow-down" aria-hidden="true" />
        </button>
      </template>

      <p class="pub-m__count u-muted">{{ t('common.total', {n: state.total}) }}</p>

      <div v-for="row in state.rows" :key="row.id" class="pcard">
        <div class="pcard__top">
          <div class="pcard__title">
            <b class="u-mono">{{ versionLabel(asRow(row)) }}</b>
            <i>{{ row.created_at }}</i>
          </div>
          <StatusTag v-bind="statusProps('publish', row.status)" />
        </div>
        <div class="pcard__fields">
          <span>
            <i>{{ t('proxy.publish.col.trigger') }}</i>
            <b>{{ dictLabel('trigger', row.trigger_type) }}</b>
          </span>
          <span>
            <i>{{ t('proxy.publish.col.operator') }}</i>
            <b>{{ row.created_by_name || '—' }}</b>
          </span>
          <span>
            <i>{{ t('proxy.publish.col.duration') }}</i>
            <b>{{ state.formatMs(row.duration_ms) || '—' }}</b>
          </span>
          <span>
            <i>{{ t('proxy.publish.col.rolled') }}</i>
            <b :class="{pcard__warn: row.rolled_back}">
              {{ row.rolled_back ? t('proxy.publish.rolledYes') : '—' }}
            </b>
          </span>
          <span v-if="row.error_message" class="pcard__wide">
            <i>{{ t('proxy.publish.col.error') }}</i>
            <b class="pcard__err">{{ row.error_message }}</b>
          </span>
        </div>
        <div class="pcard__acts">
          <van-button plain type="primary" @click="state.openDetail(asRow(row))">
            {{ t('common.detail') }}
          </van-button>
        </div>
      </div>

      <div v-if="state.error" class="pub-m__retry">
        <van-button size="small" plain type="primary" @click="state.load()">
          {{ t('common.retry') }}
        </van-button>
      </div>
    </CardList>

    <!-- 时间范围：底部动作面板 -->
    <van-action-sheet
      :show="rangeOpen"
      :actions="rangeActions"
      close-on-click-action
      :cancel-text="t('common.cancel')"
      @select="onRangeSelect"
      @cancel="rangeOpen = false"
      @update:show="rangeOpen = $event"
    />

    <!-- 详情：底部弹层 -->
    <DetailSheet
      v-model="state.detailOpen"
      :title="t('proxy.publish.detailTitle')"
      :subtitle="state.detail ? versionLabel(state.detail) : ''"
    >
      <PublishDetailMobile :state="state" />
    </DetailSheet>

    <!-- 版本内容：底部弹层 -->
    <van-popup
      :show="state.contentOpen"
      position="bottom"
      round
      closeable
      close-icon-position="top-left"
      class="pub-m__content-pop"
      :style="{maxHeight: '86%'}"
      @update:show="state.contentOpen = $event"
    >
      <div class="pub-m__content-title" role="heading" aria-level="2">
        {{ state.contentTitle }}
      </div>
      <van-skeleton v-if="state.contentLoading" :row="8" class="pub-m__content-skel" />
      <pre v-else class="pub-m__content u-mono">{{ state.contentText }}</pre>
    </van-popup>
  </div>
</template>

<style scoped lang="scss">
.pub-m {
  height: 100%;
  min-height: 0;
}

.pub-m__range {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr) max-content;
  align-items: center;
  gap: 8px;
  width: 100%;
  min-height: 44px;
  padding: 8px 18px;
  border: 0;
  border-top: 1px solid #f1f2f8;
  font: inherit;
  font-size: 14px;
  color: var(--u-text-2);
  background: #fff;
  cursor: pointer;

  > .van-icon:last-child {
    color: var(--u-text-3);
  }

  span {
    min-width: 0;
    overflow: hidden;
    text-align: left;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.pub-m__count {
  margin: 10px 16px 0;
  font-size: 12px;
}

.pub-m__retry {
  display: grid;
  justify-content: center;
  padding: 10px 0 4px;
}

.pcard {
  margin: 8px 16px 0;
  padding: 12px 12px 0;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 93%);
  box-shadow:
    0 1px 2px rgb(16 24 40 / 4%),
    0 14px 30px -26px rgb(76 81 191 / 50%);
}

.pcard__top {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 10px;
}

.pcard__title {
  display: grid;
  min-width: 0;

  b {
    font-size: 15px;
  }

  i {
    overflow: hidden;
    font-size: 12px;
    font-style: normal;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.pcard__fields {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px 12px;
  margin-top: 8px;

  > span {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: baseline;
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
    font-weight: 600;
    color: var(--u-text-2);
    overflow-wrap: anywhere;
  }
}

.pcard__wide {
  grid-column: 1 / -1;
}

.pcard__warn {
  color: #b45309;
}

.pcard__err {
  color: #be123c;
}

.pcard__acts {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  margin-top: 10px;
  padding: 10px 0;
  border-top: 1px dashed #e8ebf5;

  :deep(.van-button) {
    height: 40px;
  }
}

.pub-m__content-pop {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  overflow: hidden;

  :deep(.van-popup__close-icon--top-left) {
    top: 15px;
    left: 14px;
    color: var(--u-text-3);
    font-size: 18px;
  }
}

.pub-m__content-title {
  padding: 16px 44px 10px;
  font-size: 16px;
  font-weight: 800;
  text-align: center;
}

.pub-m__content-skel {
  padding: 8px 16px 16px;
}

.pub-m__content {
  min-height: 200px;
  margin: 0 16px;
  padding: 10px 12px calc(16px + env(safe-area-inset-bottom));
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--u-border);
  border-radius: 12px;
  background: #fbfcff;
  font-size: 11px;
  line-height: 1.7;
  color: #3a4150;
  white-space: pre;
}
</style>
