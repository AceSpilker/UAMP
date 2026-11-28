<!-- 检查记录（PC，放在 DetailDrawer 里）：最近异常、12 次耗时趋势、按状态筛选的分页记录表。只读展示，状态与翻页通过事件交回页面。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {statusProps} from '@/utils/dict'
import SparklinePc from './SparklinePc.vue'
import type {AppHealth, HealthRecord, HealthStatus} from '@/types'

withDefaults(
  defineProps<{
    app: AppHealth | null
    rows: HealthRecord[]
    total: number
    page: number
    pageSize: number
    loading: boolean
    status: HealthStatus | ''
    statusOptions: {value: HealthStatus | ''; label: string}[]
  }>(),
  {},
)

const emit = defineEmits<{
  'update:status': [value: HealthStatus | '']
  'update:page': [value: number]
}>()

const {t} = useI18n()
</script>

<template>
  <div v-if="app" class="hrec">
    <dl class="hrec__meta">
      <dt>{{ t('monitor.health.col.app') }}</dt>
      <dd>
        <b>{{ app.name }}</b>
        <span class="u-mono">{{ app.app_code }}</span>
      </dd>
      <!-- 与手机端（图 47）一致的 meta 行：健康状态 / 状态码 / 响应耗时 / 连续失败 / 最近检查 -->
      <dt>{{ t('monitor.health.col.status') }}</dt>
      <dd><StatusTag v-bind="statusProps('health', app.status)" /></dd>
      <dt>{{ t('monitor.health.col.http') }}</dt>
      <dd class="u-mono">{{ app.last_http_status ?? '—' }}</dd>
      <dt>{{ t('monitor.health.col.latency') }}</dt>
      <dd class="u-mono">{{ t('common.ms', {n: app.last_latency_ms ?? 0}) }}</dd>
      <dt>{{ t('monitor.health.col.failed') }}</dt>
      <dd :class="{hrec__failed: app.failed_count > 0}">{{ app.failed_count }}</dd>
      <dt>{{ t('monitor.health.col.checked') }}</dt>
      <dd class="u-mono">{{ formatDateTime(app.last_check_at, true) || '—' }}</dd>
      <dt>{{ t('monitor.health.latestError') }}</dt>
      <dd :class="{hrec__err: !!app.last_error}">
        {{ app.last_error || t('monitor.health.noError') }}
      </dd>
    </dl>

    <p class="hrec__sec">{{ t('monitor.health.trend') }}</p>
    <SparklinePc :points="app.recent" large />

    <div class="hrec__tools">
      <label class="hrec__label">
        <span>{{ t('monitor.health.statusFilterLabel') }}</span>
        <el-select
          size="small"
          class="hrec__select"
          :model-value="status"
          @update:model-value="emit('update:status', $event)"
        >
          <el-option
            v-for="item in statusOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </label>
    </div>

    <el-table
      v-loading="loading"
      :data="rows"
      row-key="id"
      :empty-text="t('monitor.health.recordsEmpty')"
    >
      <el-table-column :label="t('monitor.field.time')" width="190" show-overflow-tooltip>
        <template #default="{row}">
          <span class="u-mono">{{ formatDateTime(row.checked_at, true) }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('monitor.health.col.status')" width="90">
        <template #default="{row}">
          <StatusTag v-bind="statusProps('health', row.status)" />
        </template>
      </el-table-column>
      <el-table-column :label="t('monitor.health.col.http')" width="90">
        <template #default="{row}">
          <span class="u-mono">{{ row.http_status ?? '—' }}</span>
        </template>
      </el-table-column>
      <el-table-column :label="t('monitor.health.col.latency')" width="110">
        <template #default="{row}">
          <span class="u-mono">{{ t('common.ms', {n: row.latency_ms ?? 0}) }}</span>
        </template>
      </el-table-column>
      <el-table-column
        :label="t('monitor.health.latestError')"
        min-width="180"
        show-overflow-tooltip
      >
        <template #default="{row}">{{ row.error || '—' }}</template>
      </el-table-column>
    </el-table>

    <div class="hrec__pager">
      <el-pagination
        small
        background
        layout="total, prev, pager, next"
        :total="total"
        :page-size="pageSize"
        :current-page="page"
        @current-change="emit('update:page', $event)"
      />
    </div>
  </div>
</template>

<style scoped lang="scss">
.hrec {
  display: grid;
  grid-template-columns: minmax(0, 1fr); // 纵向堆叠：说明块 → 趋势 → 筛选 → 记录表 → 分页
  align-content: start;
  gap: 12px;

  &__meta {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    gap: 8px 16px;
    margin: 0;
    padding: 12px 14px;
    border: 1px solid #eceefa;
    border-radius: 12px;
    background: #f8f9ff;

    dt {
      font-size: 13px;
      color: var(--u-text-3);
      white-space: nowrap;
    }

    dd {
      display: grid;
      grid-template-columns: max-content max-content;
      align-items: center;
      gap: 8px;
      min-width: 0;
      margin: 0;
      font-size: 13px;
      font-weight: 600;
      overflow-wrap: anywhere;

      &.hrec__err {
        grid-template-columns: minmax(0, 1fr);
        color: #be123c;
      }

      &.hrec__failed {
        color: #be123c;
        font-weight: 700;
      }
    }
  }

  &__sec {
    margin: 0;
    font-size: 13px;
    font-weight: 700;
    color: var(--u-text-2);
  }

  &__tools {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: start;
  }

  &__label {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 8px;
    font-size: 13px;
    color: var(--u-text-2);
  }

  &__select {
    width: 140px;
  }

  &__pager {
    display: grid;
    justify-content: end;
  }
}
</style>
