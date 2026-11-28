<!-- 工作台（手机，Vant）：六个小统计块（一行三个）、Nginx 状态、快捷操作（一行四个）、应用运行状态列表，自上而下排列 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatRelative} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {DashboardPageState, DashboardQuick} from './useDashboard'

defineOptions({inheritAttrs: false})
const props = defineProps<DashboardPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** 统计块的图标（Vant 图标名）：语义与 PC 端统计卡一一对应 */
const STAT_ICONS: Record<string, string> = {
  appsTotal: 'apps-o', // 应用总数
  appsActive: 'passed', // 启用中
  appsUnhealthy: 'warning-o', // 异常应用
  codesActive: 'coupon-o', // 正常授权码
  codesExpiring: 'clock-o', // 7 天内过期
  pending: 'upgrade', // 待发布变更
}

/** 快捷操作的图标（Vant 图标名） */
const QUICK_ICONS: Record<DashboardQuick['key'], string> = {
  newApp: 'add-o',
  genCode: 'lock',
  publish: 'upgrade',
  viewLog: 'notes-o',
}
</script>

<template>
  <div class="dash">
    <van-pull-refresh
      v-model="state.refreshing"
      :success-text="t('common.success')"
      @refresh="state.refresh()"
    >
      <div class="dash__head">
        <b class="dash__title">{{ t('menu.dashboard') }}</b>
        <span class="dash__note">{{ state.refreshNote }}</span>
      </div>

      <div v-if="state.error" class="dash__error" role="alert">
        <van-icon name="warning-o" class="dash__error-icon" aria-hidden="true" />
        <span class="dash__error-text">{{ state.error }}</span>
        <van-button size="small" type="primary" plain @click="state.refresh()">{{
          t('common.retry')
        }}</van-button>
      </div>

      <van-skeleton v-if="state.loading && !state.hasData" :row="8" class="dash__card" />

      <template v-else>
        <!-- 统计块：一行三个 -->
        <div class="dash__card dash__stats">
          <div
            v-for="stat in state.stats"
            :key="stat.key"
            class="dash__stat"
            :class="`tone--${stat.tone}`"
            role="button"
            tabindex="0"
            @click="state.go(stat.to)"
            @keydown.enter.prevent="state.go(stat.to)"
          >
            <span class="dash__stat-ico" aria-hidden="true">
              <van-icon :name="STAT_ICONS[stat.key]" />
            </span>
            <b>{{ stat.value }}</b>
            <i>{{ stat.label }}</i>
            <em>{{ stat.note }}</em>
          </div>
        </div>

        <!-- Nginx 状态 -->
        <van-cell-group inset :title="t('dashboard.nginx.title')" class="dash__card">
          <van-cell :title="state.nginx.title" :class="`dash__cell--${state.nginx.state}`">
            <template #icon
              ><span
                class="dash__dot"
                :class="`dash__dot--${state.nginx.state}`"
                aria-hidden="true"
              ></span
            ></template>
          </van-cell>
          <van-cell
            v-for="row in state.nginx.rows"
            :key="row.label"
            :title="row.label"
            :value="row.value || '—'"
          />
          <van-cell
            v-if="state.nginx.pending > 0"
            :title="t('dashboard.pendingChanges', {n: state.nginx.pending})"
            :is-link="!!state.nginx.reviewTo"
            class="dash__cell--pending"
            @click="state.go(state.nginx.reviewTo)"
          >
            <template #value>{{ state.nginx.reviewTo ? t('dashboard.review') : '' }}</template>
          </van-cell>
        </van-cell-group>

        <!-- 快捷操作：一行四个 -->
        <van-cell-group inset :title="t('dashboard.quick.title')" class="dash__card">
          <van-grid :column-num="4" :border="false" class="dash__quick">
            <van-grid-item
              v-for="item in state.quick"
              :key="item.key"
              :icon="QUICK_ICONS[item.key]"
              :text="item.label"
              :class="`tone--${item.tone}`"
              @click="state.go(item.to)"
            />
          </van-grid>
        </van-cell-group>

        <!-- 应用运行状态：列表（图标、应用名、最近检查与耗时、健康状态） -->
        <van-cell-group inset :title="t('dashboard.health.title')" class="dash__card">
          <p v-if="state.healthRows.length === 0" class="dash__empty">{{ t('common.noData') }}</p>
          <div v-for="row in state.healthRows" :key="row.application_id" class="dash__app">
            <AppIcon :icon="row.icon" :name="row.name" size="sm" />
            <span class="dash__app-text">
              <b>{{ row.name }}</b>
              <i>
                {{ formatRelative(row.last_check_at) }}
                <template v-if="row.status !== 'unhealthy' && row.last_latency_ms !== null">
                  · {{ t('common.ms', {n: row.last_latency_ms}) }}</template
                >
                <template v-else-if="row.status === 'unhealthy'">
                  · {{ row.last_error || t('dashboard.health.connectionFailed') }}</template
                >
              </i>
            </span>
            <StatusTag v-bind="statusProps('health', row.status)" />
          </div>
        </van-cell-group>
      </template>
      <div class="dash__bottom"></div>
    </van-pull-refresh>
  </div>
</template>

<style scoped lang="scss">
.dash {
  min-width: 0;

  &__head {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 2px;
    padding: 12px 20px 0;
  }

  &__title {
    font-size: 16px;
    font-weight: 800;
  }

  &__note {
    font-size: 12px;
    color: var(--u-text-3);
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

  &__error-icon {
    font-size: 16px;
  }

  &__error-text {
    min-width: 0;
  }

  &__card {
    margin-top: 10px;
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 90%);
    box-shadow:
      0 1px 2px rgb(16 24 40 / 4%),
      0 14px 30px -26px rgb(76 81 191 / 50%);
  }

  // 统计块：一行三个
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
    min-height: 88px; // 整块可点，触控目标不小于 44px
    padding: 8px 4px;
    cursor: pointer;

    &:focus-visible {
      outline: 2px solid var(--u-primary);
      outline-offset: -2px;
    }
  }

  &__stat-ico {
    display: grid;
    place-content: center;
    width: 30px;
    height: 30px;
    margin-bottom: 2px;
    border-radius: 9px;
    font-size: 16px; // 白色图标：与统计块的渐变底配色，居中在色块里
    color: #fff;
    background: linear-gradient(135deg, var(--u-tone-2), var(--u-tone));
    box-shadow:
      0 8px 16px -8px var(--u-tone-glow),
      inset 0 1px 0 rgb(255 255 255 / 35%);
  }

  &__stat b {
    font-size: 19px;
    line-height: 1.2;
    font-weight: 800;
    font-variant-numeric: tabular-nums;
  }

  &__stat i {
    overflow: hidden;
    max-width: 100%;
    font-size: 12px;
    font-style: normal;
    color: var(--u-text-2);
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__stat em {
    overflow: hidden;
    max-width: 100%;
    font-size: 10.5px;
    font-style: normal;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    margin-right: 10px;
    vertical-align: middle;
    border-radius: 50%;
    background: var(--u-info);

    &--running {
      background: #22c55e;
    }

    &--stopped {
      background: #f43f5e;
    }

    &--unknown {
      background: #f59e0b;
    }
  }

  &__cell--running .van-cell__title {
    color: #15803d;
    font-weight: 650;
  }

  &__cell--stopped .van-cell__title {
    color: #be123c;
    font-weight: 650;
  }

  &__cell--unknown .van-cell__title {
    color: #b45309;
    font-weight: 650;
  }

  &__cell--pending {
    color: #b45309;
    background: #fffbeb;
  }

  // 快捷操作：图标用各组的色相
  &__quick {
    padding: 4px;

    :deep(.van-grid-item__icon) {
      display: inline-grid;
      place-content: center;
      width: 40px;
      height: 40px;
      margin: 0 auto;
      border-radius: 12px;
      font-size: 22px;
      color: var(--u-tone-text);
      background: var(--u-tone-soft);
    }

    :deep(.van-grid-item__text) {
      margin-top: 6px;
      padding: 0 2px;
      font-size: 12px;
      color: var(--u-text-2);
      word-break: normal; // 文字只在空格处换行（英文单词不会被从中间拆开）
      overflow-wrap: anywhere;
    }

    :deep(.van-grid-item__content) {
      min-height: 84px;
      padding: 10px 4px;
      background: none;
    }
  }

  &__app {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    min-height: 56px;
    padding: 10px 16px;
    border-top: 1px solid #f1f2f8;
  }

  &__app-text {
    display: grid;
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 14.5px;
      font-weight: 650;
      white-space: nowrap;
      text-overflow: ellipsis;
    }

    i {
      overflow: hidden;
      font-size: 12px;
      font-style: normal;
      color: var(--u-text-3);
      text-overflow: ellipsis;
    }
  }

  &__empty {
    margin: 0;
    padding: 14px 16px;
    font-size: 13px;
    color: var(--u-text-3);
    text-align: center;
  }

  &__bottom {
    height: 12px;
  }
}
</style>
