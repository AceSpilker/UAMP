<!-- 检查记录（手机，放在 DetailSheet 里）：最近异常、12 次耗时趋势、按状态筛选，记录列表上拉加载。只读展示；状态与加载状态通过 update 事件交回页面。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {statusProps} from '@/utils/dict'
import SparklineMobile from './SparklineMobile.vue'
import type {AppHealth, HealthRecord, HealthStatus} from '@/types'

const props = defineProps<{
  app: AppHealth | null
  rows: HealthRecord[]
  total: number
  /** van-list 的加载中（经 update:loading 写回页面的 ref） */
  loading: boolean
  finished: boolean
  status: HealthStatus | ''
  statusOptions: {value: HealthStatus | ''; label: string}[]
}>()

const emit = defineEmits<{
  'update:status': [value: HealthStatus | '']
  'update:loading': [value: boolean]
  load: []
}>()

const {t} = useI18n()

// van-dropdown-item 的选项是 {text, value} 形状，在这里换名
const dropdownOptions = computed(() =>
  props.statusOptions.map((item) => ({text: item.label, value: item.value})),
)
</script>

<template>
  <div v-if="app" class="hrecm">
    <div class="hrecm__meta">
      <p class="hrecm__line">
        <b>{{ app.name }}</b>
        <span class="u-mono">{{ app.app_code }}</span>
      </p>
      <!-- 图 47 的 meta 行：健康状态 / 状态码 / 响应耗时 / 连续失败 / 最近检查 -->
      <p class="hrecm__line">
        <i>{{ t('monitor.health.col.status') }}</i>
        <StatusTag v-bind="statusProps('health', app.status)" />
      </p>
      <p class="hrecm__line">
        <i>{{ t('monitor.health.col.http') }}</i>
        <b class="u-mono">{{ app.last_http_status ?? '—' }}</b>
      </p>
      <p class="hrecm__line">
        <i>{{ t('monitor.health.col.latency') }}</i>
        <b class="u-mono">{{ t('common.ms', {n: app.last_latency_ms ?? 0}) }}</b>
      </p>
      <p class="hrecm__line">
        <i>{{ t('monitor.health.col.failed') }}</i>
        <b :class="{hrecm__failed: app.failed_count > 0}">{{ app.failed_count }}</b>
      </p>
      <p class="hrecm__line">
        <i>{{ t('monitor.health.col.checked') }}</i>
        <b class="u-mono">{{ formatDateTime(app.last_check_at, true) || '—' }}</b>
      </p>
      <p class="hrecm__line">
        <i>{{ t('monitor.health.latestError') }}</i>
        <b :class="{hrecm__err: !!app.last_error}">
          {{ app.last_error || t('monitor.health.noError') }}
        </b>
      </p>
    </div>

    <p class="hrecm__sec">{{ t('monitor.health.trend') }}</p>
    <SparklineMobile :points="app.recent" large />

    <van-dropdown-menu class="hrecm__menu">
      <van-dropdown-item
        :model-value="status"
        :options="dropdownOptions"
        @update:model-value="emit('update:status', $event)"
      />
    </van-dropdown-menu>

    <van-list
      :loading="loading"
      :finished="finished"
      :finished-text="rows.length ? t('common.noMore') : ''"
      :loading-text="t('common.loading')"
      :immediate-check="false"
      @update:loading="emit('update:loading', $event)"
      @load="emit('load')"
    >
      <div v-for="row in rows" :key="row.id" class="hrecm__row">
        <span class="hrecm__time u-mono">{{ formatDateTime(row.checked_at, true) }}</span>
        <StatusTag v-bind="statusProps('health', row.status)" />
        <span class="hrecm__http u-mono">{{ row.http_status ?? '—' }}</span>
        <span class="hrecm__ms u-mono">{{ t('common.ms', {n: row.latency_ms ?? 0}) }}</span>
        <i v-if="row.error" class="hrecm__error">{{ row.error }}</i>
      </div>
      <p v-if="!rows.length && !loading" class="hrecm__empty">
        {{ t('monitor.health.recordsEmpty') }}
      </p>
    </van-list>
    <div class="hrecm__bottom"></div>
  </div>
</template>

<style scoped lang="scss">
.hrecm {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 10px;

  &__meta {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 6px;
    padding: 10px 12px;
    border: 1px solid #eceefa;
    border-radius: 12px;
    background: #f8f9ff;
  }

  &__line {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: center;
    gap: 8px;
    margin: 0;
    font-size: 13px;
    overflow-wrap: anywhere;

    b {
      min-width: 0;
      font-weight: 600;
    }

    i {
      font-size: 12px;
      font-style: normal;
      color: var(--u-text-3);
      white-space: nowrap;
    }
  }

  &__err {
    color: #be123c;
  }

  &__failed {
    color: #be123c;
    font-weight: 700;
  }

  &__sec {
    margin: 0;
    font-size: 13px;
    font-weight: 700;
    color: var(--u-text-2);
  }

  &__menu {
    border: 1px solid var(--u-border);
    border-radius: 10px;
  }

  &__row {
    display: grid;
    grid-template-columns: max-content max-content max-content max-content;
    align-items: center;
    justify-content: start;
    gap: 8px;
    padding: 9px 2px;
    font-size: 12.5px;
    border-top: 1px solid #f1f2f8;

    &:first-child {
      border-top: 0;
    }
  }

  &__time {
    font-size: 12px;
  }

  &__http {
    color: var(--u-text-2);
  }

  &__ms {
    color: var(--u-text-3);
  }

  &__error {
    grid-column: 1 / -1;
    font-size: 12px;
    font-style: normal;
    color: #be123c;
    overflow-wrap: anywhere;
  }

  &__empty {
    margin: 0;
    padding: 16px 0;
    font-size: 13px;
    color: var(--u-text-3);
    text-align: center;
  }

  &__bottom {
    height: calc(8px + env(safe-area-inset-bottom));
  }
}
</style>
