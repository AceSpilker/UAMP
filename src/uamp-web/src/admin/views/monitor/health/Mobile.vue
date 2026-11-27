<!-- 应用健康检查（手机，Vant）：检索区固定（CardList 骨架），统计块、过期提醒与应用卡片随列表滚动；检查记录从底部弹出 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import CardList from '@/components/mobile/CardList/CardList.vue'
import DetailSheet from '@/components/mobile/DetailSheet/DetailSheet.vue'
import {formatDateTime, formatRelative} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import HealthRecordsMobile from './HealthRecordsMobile.vue'
import SparklineMobile from './SparklineMobile.vue'
import type {HealthPageState} from './useHealth'

defineOptions({inheritAttrs: false})
const props = defineProps<HealthPageState>()
const {t} = useI18n()
const state = useViewProps(props)

// van-dropdown-item 的选项是 {text, value} 形状，在这里换名
const statusDropdown = computed(() =>
  state.statusOptions.map((item) => ({text: item.label, value: item.value})),
)
</script>

<template>
  <div class="hpm">
    <!-- 健康汇总不分页：finished 恒为 true，只有下拉刷新；"没有更多了"字样按页隐藏 -->
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="true"
      :empty="state.rows.length === 0 && !state.error"
      :empty-text="t('monitor.health.empty')"
      :error="null"
      @refresh="state.refresh()"
    >
      <template #search>
        <div class="hpm__search">
          <van-search
            v-model="state.kw"
            shape="round"
            :placeholder="t('monitor.health.kwPlaceholder')"
          />
          <van-dropdown-menu>
            <van-dropdown-item v-model="state.statusFilter" :options="statusDropdown" />
          </van-dropdown-menu>
          <p class="hpm__updated">
            {{ t('monitor.health.updatedAt', {time: formatDateTime(state.generatedAt, true)}) }}
          </p>
        </div>
      </template>

      <!-- 统计块：一行三个，随列表滚动 -->
      <div class="hpm__card hpm__stats">
        <div
          v-for="card in state.summary"
          :key="card.key"
          class="hpm__stat"
          :class="`tone--${card.tone}`"
        >
          <b>{{ card.value }}</b>
          <i>{{ card.label }}</i>
        </div>
      </div>

      <van-notice-bar
        v-if="state.hasData && state.stale"
        wrapable
        :scrollable="false"
        left-icon="warning-o"
        :text="t('monitor.health.staleBanner')"
        class="hpm__notice"
      />

      <div v-if="state.error" class="hpm__error" role="alert">
        <van-icon name="warning-o" aria-hidden="true" />
        <span class="hpm__error-text">{{ state.error }}</span>
        <van-button size="small" type="primary" plain @click="state.load(true)">
          {{ t('common.retry') }}
        </van-button>
      </div>

      <van-skeleton v-if="state.loading && !state.hasData" :row="6" class="hpm__card" />

      <!-- 应用卡片：异常在前（接口顺序） -->
      <div v-for="row in state.rows" :key="row.application_id" class="hpm__item">
        <div class="hpm__top">
          <AppIcon :icon="row.icon" :name="row.name" size="sm" />
          <span class="hpm__title">
            <b>{{ row.name }}</b>
            <i class="u-mono">{{ row.app_code }}</i>
          </span>
          <StatusTag v-bind="statusProps('health', row.status)" />
        </div>
        <div class="hpm__fields">
          <span>
            <i>{{ t('monitor.health.col.http') }}</i>
            <b class="u-mono">{{ row.last_http_status ?? '—' }}</b>
          </span>
          <span>
            <i>{{ t('monitor.health.col.latency') }}</i>
            <b class="u-mono">{{ t('common.ms', {n: row.last_latency_ms ?? 0}) }}</b>
          </span>
          <span>
            <i>{{ t('monitor.health.col.failed') }}</i>
            <b class="hpm__failed">{{ row.failed_count }}</b>
          </span>
          <span>
            <i>{{ t('monitor.health.col.checked') }}</i>
            <b>{{ formatRelative(row.last_check_at) || '—' }}</b>
          </span>
          <span v-if="row.url" class="hpm__wide">
            <i>{{ t('monitor.health.col.app') }}</i>
            <b class="u-mono">{{ row.url }}</b>
          </span>
          <span v-if="row.last_error" class="hpm__wide">
            <i>{{ t('monitor.health.latestError') }}</i>
            <b class="hpm__error-text">{{ row.last_error }}</b>
          </span>
          <span v-if="row.stale" class="hpm__wide hpm__stale">{{
            t('monitor.health.staleRow')
          }}</span>
        </div>
        <div class="hpm__trend">
          <i>{{ t('monitor.health.trend') }}</i>
          <SparklineMobile :points="row.recent" />
        </div>
        <div class="hpm__acts">
          <van-button
            size="small"
            plain
            type="primary"
            :loading="state.checkingIds.has(row.application_id)"
            :disabled="!state.canCheck"
            @click="state.checkOne(row)"
          >
            {{ t('monitor.health.checkNow') }}
          </van-button>
          <van-button size="small" plain type="primary" @click="state.openRecords(row)">
            {{ t('monitor.health.records') }}
          </van-button>
        </div>
      </div>
    </CardList>

    <!-- 检查记录：底部弹层（图 47） -->
    <DetailSheet
      v-model="state.recordsOpen"
      :title="t('monitor.health.recordsTitle')"
      :subtitle="state.recordsApp?.name ?? ''"
    >
      <HealthRecordsMobile
        :app="state.recordsApp"
        :rows="state.recordsRows"
        :total="state.recordsTotal"
        :loading="state.recordsLoading"
        :finished="state.recordsFinished"
        :status="state.recordsStatus"
        :status-options="state.recordsStatusOptions"
        @update:status="state.setRecordsStatus"
        @update:loading="state.recordsLoading = $event"
        @load="state.loadMoreRecords()"
      />
    </DetailSheet>
  </div>
</template>

<style scoped lang="scss">
.hpm {
  min-width: 0;
  height: 100%;

  // 汇总不分页，不存在"没有更多了"
  :deep(.van-list__finished-text) {
    display: none;
  }

  &__search {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    padding-bottom: 4px;
  }

  &__updated {
    margin: 0;
    padding: 0 16px 6px;
    font-size: 11.5px;
    color: var(--u-text-3);
  }

  &__card {
    margin: 10px 16px 0;
    padding: 4px 0;
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 90%);
    box-shadow:
      0 1px 2px rgb(16 24 40 / 4%),
      0 14px 30px -26px rgb(76 81 191 / 50%);
  }

  &__stats {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 1px;
    padding: 4px 0;
  }

  &__stat {
    display: grid;
    justify-items: center;
    gap: 1px;
    min-width: 0;
    min-height: 64px; // 整块可读，高度不小于触控目标
    padding: 8px 4px;

    b {
      font-size: 20px;
      line-height: 1.2;
      font-weight: 800;
      font-variant-numeric: tabular-nums;
    }

    i {
      overflow: hidden;
      max-width: 100%;
      font-size: 12px;
      font-style: normal;
      color: var(--u-text-2);
      white-space: nowrap;
      text-overflow: ellipsis;
    }
  }

  &__notice {
    margin: 10px 16px 0;
    border-radius: 12px;
  }

  &__error {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    margin: 10px 16px 0;
    padding: 9px 12px;
    border-radius: 12px;
    font-size: 13px;
    color: #be123c;
    background: #ffe9ec;
  }

  &__error-text {
    min-width: 0;
    overflow-wrap: anywhere;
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
    grid-template-columns: auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
  }

  &__title {
    display: grid;
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 15px;
      font-weight: 700;
      white-space: nowrap;
      text-overflow: ellipsis;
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

  &__fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 12px;
    margin-top: 8px;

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
      font-weight: 600;
      color: var(--u-text-2);
      overflow-wrap: anywhere;
    }
  }

  &__wide {
    grid-column: 1 / -1;
  }

  &__stale {
    font-size: 12px;
    color: var(--u-warning);
  }

  &__failed {
    font-variant-numeric: tabular-nums;
  }

  &__trend {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: end;
    gap: 8px;
    margin-top: 10px;
    padding-top: 10px;
    border-top: 1px dashed #e8ebf5;

    > i {
      font-size: 12px;
      font-style: normal;
      color: var(--u-text-3);
    }
  }

  &__acts {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: minmax(0, 1fr);
    gap: 8px;
    margin-top: 10px;
    padding: 10px 0;

    :deep(.van-button) {
      height: 40px; // 触控目标不小于 40px
    }
  }
}
</style>
