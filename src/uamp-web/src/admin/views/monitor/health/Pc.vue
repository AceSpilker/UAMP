<!-- 应用健康检查（PC 与平板，Element Plus）：统计卡、过期警示、筛选、健康列表（异常在前）、检查记录抽屉。整页在内容区里滚动。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import DetailDrawer from '@/components/pc/DetailDrawer/DetailDrawer.vue'
import {formatDateTime, formatRelative} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import HealthRecordsPc from './HealthRecordsPc.vue'
import SparklinePc from './SparklinePc.vue'
import type {AppHealth} from '@/types'
import type {HealthPageState} from './useHealth'

defineOptions({inheritAttrs: false})
const props = defineProps<HealthPageState>()
const {t} = useI18n()
const state = useViewProps(props)

// 模板里拿到的行是表格的宽松类型：在这里收窄成 AppHealth
const asApp = (row: unknown) => row as AppHealth
</script>

<template>
  <div class="hp">
    <!-- 统计卡：随筛选变化 -->
    <div class="hp__stats">
      <div
        v-for="card in state.summary"
        :key="card.key"
        class="hp__stat"
        :class="`tone--${card.tone}`"
      >
        <i>{{ card.label }}</i>
        <b>{{ card.value }}</b>
      </div>
    </div>

    <!-- 结果已过期：通常是 worker 没有在跑 -->
    <el-alert
      v-if="state.hasData && state.stale"
      type="warning"
      show-icon
      :closable="false"
      :title="t('monitor.health.staleBanner')"
      class="hp__stale"
    />

    <!-- 请求失败：提示 + 重试 -->
    <div v-if="state.error" class="hp__error" role="alert">
      <el-alert type="error" show-icon :closable="false" :title="state.error" />
      <el-button type="primary" plain @click="state.load(true)">{{ t('common.retry') }}</el-button>
    </div>

    <el-skeleton v-if="state.loading && !state.hasData" :rows="8" animated />

    <template v-else>
      <!-- 筛选与操作 -->
      <div class="hp__card hp__tools">
        <el-input
          v-model="state.kw"
          class="hp__kw"
          clearable
          :placeholder="t('monitor.health.kwPlaceholder')"
          :prefix-icon="'Search'"
        />
        <el-select
          v-model="state.statusFilter"
          class="hp__status"
          :placeholder="t('monitor.health.statusAll')"
        >
          <el-option
            v-for="item in state.statusOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
        <span class="hp__updated">{{
          t('monitor.health.updatedAt', {time: formatDateTime(state.generatedAt, true)})
        }}</span>
        <div class="hp__acts">
          <el-button :loading="state.loading" @click="state.load(true)">{{
            t('common.refresh')
          }}</el-button>
          <el-button
            v-if="state.canCheck"
            type="primary"
            :loading="state.recheckRunning"
            @click="state.checkAll()"
          >
            {{ state.recheckLabel }}
          </el-button>
        </div>
      </div>

      <!-- 健康列表：接口已按"异常在前"排序，这里不再排序 -->
      <div class="hp__card">
        <el-table
          v-loading="state.loading"
          :data="state.rows"
          row-key="application_id"
          :empty-text="t('monitor.health.empty')"
        >
          <el-table-column :label="t('monitor.health.col.app')" min-width="230">
            <template #default="{row}">
              <el-tooltip
                :content="`${row.name}（${row.app_code}）${row.url ? ` ${row.url}` : ''}`"
                placement="top"
                :show-after="200"
              >
                <span class="hp__app">
                  <AppIcon :icon="row.icon" :name="row.name" size="sm" />
                  <span class="hp__app-text">
                    <b class="u-ellipsis">{{ row.name }}</b>
                    <i class="u-mono">{{ row.app_code }}</i>
                    <i v-if="row.url" class="u-mono hp__app-url">{{ row.url }}</i>
                  </span>
                </span>
              </el-tooltip>
            </template>
          </el-table-column>
          <el-table-column :label="t('monitor.health.col.status')" width="120">
            <template #default="{row}">
              <el-tooltip
                :content="row.last_error || t('monitor.health.noError')"
                :disabled="!row.last_error"
                placement="top"
                :show-after="200"
              >
                <StatusTag v-bind="statusProps('health', row.status)" />
              </el-tooltip>
              <i v-if="row.stale" class="hp__stale-mark">{{ t('monitor.health.staleRow') }}</i>
            </template>
          </el-table-column>
          <el-table-column :label="t('monitor.health.col.http')" width="90">
            <template #default="{row}">
              <span class="u-mono">{{ row.last_http_status ?? '—' }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('monitor.health.col.latency')" min-width="170">
            <template #default="{row}">
              <el-tooltip
                v-if="row.status === 'unhealthy' && row.last_error"
                :content="row.last_error"
                placement="top"
                :show-after="200"
              >
                <span class="hp__lat-err">{{ row.last_error }}</span>
              </el-tooltip>
              <span v-else class="hp__lat">
                <el-progress
                  :percentage="state.latencyPercent(row.last_latency_ms)"
                  :color="state.latencyColor(row.last_latency_ms)"
                  :stroke-width="8"
                  :show-text="false"
                />
                <span class="u-mono">{{ t('common.ms', {n: row.last_latency_ms ?? 0}) }}</span>
              </span>
            </template>
          </el-table-column>
          <el-table-column :label="t('monitor.health.col.trend')" width="130">
            <template #default="{row}">
              <SparklinePc :points="row.recent" />
            </template>
          </el-table-column>
          <el-table-column :label="t('monitor.health.col.failed')" width="90">
            <template #default="{row}">
              <span class="hp__failed" :class="{'hp__failed--bad': row.failed_count > 0}">
                {{ row.failed_count }}
              </span>
            </template>
          </el-table-column>
          <el-table-column :label="t('monitor.health.col.checked')" width="160">
            <template #default="{row}">{{ formatRelative(row.last_check_at) || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('common.actions')" width="160" fixed="right">
            <template #default="{row}">
              <el-button
                v-if="state.canCheck"
                link
                type="primary"
                :loading="state.checkingIds.has(row.application_id)"
                @click="state.checkOne(asApp(row))"
              >
                {{ t('monitor.health.checkNow') }}
              </el-button>
              <el-button link type="primary" @click="state.openRecords(asApp(row))">
                {{ t('monitor.health.records') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </template>

    <!-- 检查记录：最近异常 + 12 次耗时趋势 + 分页记录 -->
    <DetailDrawer
      v-model="state.recordsOpen"
      :title="t('monitor.health.recordsTitle')"
      :subtitle="state.recordsApp?.name ?? ''"
      :width="560"
    >
      <HealthRecordsPc
        :app="state.recordsApp"
        :rows="state.recordsRows"
        :total="state.recordsTotal"
        :page="state.recordsPage"
        :page-size="state.recordsPageSize"
        :loading="state.recordsLoading"
        :status="state.recordsStatus"
        :status-options="state.recordsStatusOptions"
        @update:status="state.setRecordsStatus"
        @update:page="state.setRecordsPage"
      />
    </DetailDrawer>
  </div>
</template>

<style scoped lang="scss">
@use '../../../../styles/mixins' as *;

.hp {
  @include page;
}

.hp__stats {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.hp__stat {
  display: grid;
  gap: 2px;
  min-width: 0;
  padding: 12px 14px;
  border: 1px solid #e8eaf6;
  border-radius: 14px;
  background: radial-gradient(150% 100% at 100% 0%, var(--u-tone-soft) 0%, #fff 60%);
  box-shadow:
    0 1px 2px rgb(16 24 40 / 4%),
    0 14px 30px -22px var(--u-tone-glow);

  i {
    font-size: 12px;
    font-style: normal;
    color: var(--u-text-3);
  }

  b {
    font-size: 22px;
    line-height: 1.2;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
  }
}

.hp__stale {
  border-radius: 12px;
}

.hp__error {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;

  .el-alert {
    border-radius: 12px;
  }
}

.hp__card {
  @include card;

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
  padding: 12px 16px 14px;
}

.hp__tools {
  grid-template-columns: minmax(180px, 1fr) 150px minmax(0, 1fr) max-content;
  align-items: center;

  .hp__kw,
  .hp__status {
    width: 100%;
  }
}

.hp__updated {
  font-size: 12.5px;
  color: var(--u-text-3);
  white-space: nowrap;
}

.hp__acts {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  gap: 10px;
}

.hp__app {
  display: inline-grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 10px;
}

// 名称一行、编码小字灰字另起一行（对齐原型），检测地址再一行
.hp__app-text {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;

  b {
    font-size: 13.5px;
    font-weight: 650;
    line-height: 1.3;
  }

  i {
    overflow: hidden;
    font-size: 11.5px;
    font-style: normal;
    line-height: 1.4;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.hp__app-url {
  color: var(--u-text-3);
}

.hp__stale-mark {
  margin-left: 6px;
  font-size: 11px;
  font-style: normal;
  color: var(--u-warning);
}

.hp__lat {
  display: grid;
  grid-template-columns: 90px max-content;
  align-items: center;
  gap: 8px;

  :deep(.el-progress) {
    width: 90px;
  }

  :deep(.el-progress-bar__outer) {
    background-color: #e9ecf7;
  }
}

.hp__lat-err {
  display: block;
  overflow: hidden;
  font-size: 12px;
  color: #be123c;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.hp__failed {
  font-variant-numeric: tabular-nums;

  &--bad {
    color: #be123c;
    font-weight: 700;
  }
}
</style>
