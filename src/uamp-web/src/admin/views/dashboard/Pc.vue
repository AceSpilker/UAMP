<!-- 工作台（PC 与平板，Element Plus）：一行五个统计卡 + 三栏明细（Nginx 状态、授权码构成、快捷操作）+ 应用运行状态（全宽） -->
<script setup lang="ts">
import {computed, type Component} from 'vue'
import {useI18n} from 'vue-i18n'
import {
  AlarmClock,
  CircleCheck,
  Clock,
  Document,
  Grid,
  Key,
  Plus,
  Upload,
  Warning,
} from '@element-plus/icons-vue'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatRelative} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {DashboardPageState, DashboardQuick, DashboardStat} from './useDashboard'

defineOptions({inheritAttrs: false})
const props = defineProps<DashboardPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** 统计卡的图标：语义与指标对应，白色线稿放在卡片左侧的渐变色块里 */
const STAT_ICONS: Record<DashboardStat['key'], Component> = {
  appsTotal: Grid, // 应用总数
  appsActive: CircleCheck, // 启用中
  appsUnhealthy: Warning, // 异常应用
  codesActive: Key, // 正常授权码
  codesExpiring: AlarmClock, // 7 天内过期
  pending: Clock, // 待发布变更（手机端第 6 块也用它）
}

/** 快捷操作的图标 */
const QUICK_ICONS: Record<DashboardQuick['key'], Component> = {
  newApp: Plus,
  genCode: Key,
  publish: Upload,
  viewLog: Document,
}

const pcStats = computed(() => state.stats.filter((stat) => !stat.mobileOnly))

/** 环形图：各色段按占比拼成 conic-gradient */
const donut = computed(() => {
  const segments = state.codes.segments
  const total = segments.reduce((sum, item) => sum + item.value, 0)
  if (total <= 0) return 'conic-gradient(#e5e7f0 0 100%)'
  let at = 0
  const stops = segments.map((item) => {
    const from = (at / total) * 100
    at += item.value
    const to = (at / total) * 100
    return `${item.color} ${from}% ${to}%`
  })
  return `conic-gradient(${stops.join(', ')})`
})

/** 卡片整体是一个链接：有入口才拦下点击去做站内跳转 */
function onStat(stat: DashboardStat, event: MouseEvent) {
  if (!stat.to) return
  event.preventDefault()
  state.go(stat.to)
}

function onQuick(item: DashboardQuick, event: MouseEvent) {
  if (!item.to) return
  event.preventDefault()
  state.go(item.to)
}

/** 响应耗时：进度条长短表示快慢（1 秒走满），颜色按快慢分三档 */
function latencyPercent(ms: number | null): number {
  return ms === null ? 0 : Math.min(100, Math.round(ms / 10))
}

function latencyColor(ms: number | null): string {
  if (ms === null) return '#e5e7f0'
  if (ms < 300) return '#22c55e'
  if (ms < 1000) return '#f59e0b'
  return '#f43f5e'
}
</script>

<template>
  <div class="dash">
    <div class="dash__head">
      <h2 class="dash__title">{{ t('menu.dashboard') }}</h2>
      <div class="dash__tools">
        <span class="dash__live"
          ><span class="dash__live-dot" aria-hidden="true"></span>{{ state.refreshNote }}</span
        >
        <el-button :loading="state.loading" @click="state.refresh()">{{
          t('common.refresh')
        }}</el-button>
      </div>
    </div>

    <!-- 刷新失败：提示 + 重试（已有的数据保留在下面） -->
    <div v-if="state.error" class="dash__error" role="alert">
      <el-alert
        type="error"
        show-icon
        :closable="false"
        :title="state.error"
        class="dash__error-alert"
      />
      <el-button @click="state.refresh()">{{ t('common.retry') }}</el-button>
    </div>

    <el-skeleton v-if="state.loading && !state.hasData" :rows="8" animated />

    <template v-else>
      <!-- 统计卡：每张一种颜色，点击进入对应页面 -->
      <div class="dash__stats">
        <component
          :is="stat.to ? 'a' : 'div'"
          v-for="stat in pcStats"
          :key="stat.key"
          class="stat"
          :class="`tone--${stat.tone}`"
          :href="stat.to ?? undefined"
          @click="onStat(stat, $event)"
        >
          <span class="stat__ico" aria-hidden="true">
            <el-icon><component :is="STAT_ICONS[stat.key]" /></el-icon>
          </span>
          <span class="stat__body">
            <i>{{ stat.label }}</i>
            <b>{{ stat.value }}</b>
          </span>
          <span class="stat__note">{{ stat.note }}</span>
        </component>
      </div>

      <!-- 三栏明细：1.3 : 1 : 1 -->
      <div class="dash__row dash__row--3">
        <section class="dash__card">
          <div class="dash__card-head">
            <b>{{ t('dashboard.nginx.title') }}</b>
            <span class="dash__state" :class="`dash__state--${state.nginx.state}`">
              <span class="dash__state-dot" aria-hidden="true"></span>
              {{ state.nginx.title }}
            </span>
          </div>
          <div class="dash__kv">
            <div v-for="row in state.nginx.rows" :key="row.label" class="dash__kv-item">
              <i>{{ row.label }}</i>
              <b>{{ row.value || '—' }}</b>
            </div>
          </div>
          <div v-if="state.nginx.pending > 0" class="dash__notice">
            <span>{{ t('dashboard.pendingChanges', {n: state.nginx.pending}) }}</span>
            <el-button
              v-if="state.nginx.reviewTo"
              link
              type="primary"
              @click="state.go(state.nginx.reviewTo)"
            >
              {{ t('dashboard.review') }}
            </el-button>
          </div>
        </section>

        <section class="dash__card">
          <div class="dash__card-head">
            <b>{{ t('dashboard.codes.title') }}</b>
            <span class="dash__count">{{
              t('dashboard.codes.total', {n: state.codes.total})
            }}</span>
          </div>
          <div class="dash__donut-row">
            <div class="dash__donut" :style="{background: donut}" aria-hidden="true">
              <div class="dash__donut-center">
                <b>{{ state.codes.total }}</b>
                <i>{{ t('dashboard.codes.all') }}</i>
              </div>
            </div>
            <ul class="dash__legend">
              <li v-for="segment in state.codes.segments" :key="segment.key">
                <i
                  class="dash__legend-ico"
                  :style="{background: segment.color}"
                  aria-hidden="true"
                ></i>
                <span>{{ segment.label }}</span>
                <b>{{ segment.value }}</b>
              </li>
            </ul>
          </div>
        </section>

        <section class="dash__card">
          <div class="dash__card-head">
            <b>{{ t('dashboard.quick.title') }}</b>
          </div>
          <div class="dash__quick">
            <component
              :is="item.to ? 'a' : 'div'"
              v-for="item in state.quick"
              :key="item.key"
              class="dash__quick-btn"
              :class="`tone--${item.tone}`"
              :href="item.to ?? undefined"
              @click="onQuick(item, $event)"
            >
              <el-icon><component :is="QUICK_ICONS[item.key]" /></el-icon>
              <span>{{ item.label }}</span>
            </component>
          </div>
        </section>
      </div>

      <!-- 应用运行状态：全宽（原型的"最近发布""提醒"两栏已按图 11 移除） -->
      <section class="dash__card">
        <div class="dash__card-head">
          <b>
            {{ t('dashboard.health.title') }}
            <i class="dash__hint">{{ t('dashboard.health.sub') }}</i>
          </b>
          <el-button
            v-if="state.healthLink"
            link
            type="primary"
            @click="state.go(state.healthLink)"
          >
            {{ t('dashboard.health.viewAll') }}
          </el-button>
        </div>
        <el-table
          v-loading="state.loading"
          :data="state.healthRows"
          show-overflow-tooltip
          :empty-text="t('common.noData')"
        >
          <el-table-column :label="t('dashboard.health.app')" min-width="200">
            <template #default="{row}">
              <span class="dash__app">
                <AppIcon :icon="row.icon" :name="row.name" size="sm" />
                <span class="dash__app-text">
                  <b>{{ row.name }}</b>
                  <i>{{ row.app_code }}</i>
                </span>
              </span>
            </template>
          </el-table-column>
          <el-table-column :label="t('dashboard.health.path')" min-width="140">
            <template #default="{row}"
              ><span class="u-mono">{{ row.url ?? row.app_code }}</span></template
            >
          </el-table-column>
          <el-table-column :label="t('dashboard.health.status')" width="110">
            <template #default="{row}"
              ><StatusTag v-bind="statusProps('health', row.status)"
            /></template>
          </el-table-column>
          <el-table-column :label="t('dashboard.health.latency')" width="160">
            <template #default="{row}">
              <span v-if="row.status === 'unhealthy'" class="dash__lat-fail">
                {{ row.last_error || t('dashboard.health.connectionFailed') }}
              </span>
              <span v-else class="dash__lat">
                <el-progress
                  :percentage="latencyPercent(row.last_latency_ms)"
                  :color="latencyColor(row.last_latency_ms)"
                  :stroke-width="8"
                  :show-text="false"
                />
                <span class="u-mono">{{ t('common.ms', {n: row.last_latency_ms ?? 0}) }}</span>
              </span>
            </template>
          </el-table-column>
          <el-table-column :label="t('dashboard.health.checked')" width="160">
            <template #default="{row}">
              <span class="dash__checked">
                {{ formatRelative(row.last_check_at) }}
                <i v-if="row.stale"> · {{ t('common.stale') }}</i>
              </span>
            </template>
          </el-table-column>
        </el-table>
      </section>
    </template>
  </div>
</template>

<style scoped lang="scss">
@use '../../../styles/breakpoints' as *;
@use '../../../styles/mixins' as *;

.dash {
  @include page;

  // 工作台不是列表页：内容不足一屏时也把页面根撑满内容区（体验问题 12）
  min-height: 100%;
}

.dash__head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;
  padding: 2px 2px 0;
}

.dash__title {
  margin: 0;
  font-size: 18px;
  font-weight: 800;
  letter-spacing: 0.2px;
}

.dash__tools {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 12px;
}

.dash__live {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 6px;
  padding: 2px 10px;
  border: 1px solid #b6ecc8;
  border-radius: 99px;
  font-size: 12px;
  font-weight: 650;
  color: #15803d;
  background: #e9fbef;
}

.dash__live-dot {
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #22c55e;
}

.dash__error {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;

  .dash__error-alert {
    border-radius: 12px;
  }
}

// 统计卡：桌面一行五个等分
.dash__stats {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;

  @include tablet-down {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

.stat {
  position: relative;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  grid-template-rows: auto auto;
  place-items: center start;
  gap: 8px 10px;
  min-width: 0;
  padding: 14px;
  border: 1px solid #e8eaf6;
  border-radius: 14px;
  color: inherit;
  text-decoration: none;
  background: radial-gradient(150% 100% at 100% 0%, var(--u-tone-soft) 0%, #fff 60%);
  box-shadow:
    0 1px 2px rgb(16 24 40 / 4%),
    0 14px 30px -22px var(--u-tone-glow);
  transition:
    transform 0.16s,
    box-shadow 0.16s;

  &:focus-visible {
    outline: 2px solid var(--u-primary);
    outline-offset: 2px;
  }
}

.stat__ico {
  display: grid;
  place-content: center;
  width: 38px;
  height: 38px;
  border-radius: 11px;
  font-size: 20px; // 白色线稿图标：与卡片渐变底配色，居中在色块里
  color: #fff;
  background: linear-gradient(135deg, var(--u-tone-2), var(--u-tone));
  box-shadow:
    0 8px 16px -8px var(--u-tone-glow),
    inset 0 1px 0 rgb(255 255 255 / 35%);
}

.stat__body {
  display: grid;
  min-width: 0;

  i {
    font-size: 12px;
    font-style: normal;
    line-height: 1.3;
    color: var(--u-text-3);
  }

  b {
    font-size: 24px;
    line-height: 1.2;
    font-weight: 800;
    letter-spacing: -0.4px;
    font-variant-numeric: tabular-nums;
  }
}

.stat__note {
  grid-column: 1 / -1;
  font-size: 11.5px;
  line-height: 1.3;
  color: var(--u-text-3);
}

.dash__row {
  display: grid;
  gap: 12px;
  min-width: 0;

  & > .dash__card {
    min-width: 0;
  }

  &--3 {
    grid-template-columns: 1.3fr 1fr 1fr;

    @include tablet-down {
      grid-template-columns: minmax(0, 1fr);
    }
  }
}

.dash__card {
  @include card;

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 10px;
  padding: 14px 16px;
}

.dash__card-head {
  @include card-head;

  margin-bottom: 0;

  > b {
    display: grid;
    grid-template-columns: max-content max-content;
    align-items: baseline;
    gap: 12px;
    font-weight: 700;
  }
}

.dash__count {
  font-size: 12.5px;
  color: var(--u-text-3);
}

.dash__hint {
  font-size: 12px;
  font-style: normal;
  font-weight: 500;
  color: var(--u-text-3);
}

.dash__state {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  font-weight: 650;
  color: #15803d;

  &--stopped {
    color: #be123c;
  }

  &--unknown {
    color: #b45309;
  }
}

.dash__state-dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #22c55e;
  animation: dash-pulse 2s ease-out infinite;

  .dash__state--stopped & {
    background: #f43f5e;
    animation: none;
  }

  .dash__state--unknown & {
    background: #f59e0b;
    animation: none;
  }
}

// 键值块：两个一行
.dash__kv {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px 12px;
}

.dash__kv-item {
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid #eef0f8;
  border-radius: 10px;
  background: #fafbff;

  i {
    display: block;
    font-size: 11.5px;
    font-style: normal;
    color: var(--u-text-3);
  }

  b {
    display: block;
    overflow: hidden;
    font-size: 13px;
    font-weight: 650;
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.dash__notice {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 6px;
  padding: 6px 10px;
  border: 1px solid #fbe3ad;
  border-radius: 10px;
  font-size: 12.5px;
  color: #b45309;
  background: #fff7e0;
}

.dash__donut-row {
  display: grid;
  grid-template-columns: 112px minmax(0, 1fr);
  align-items: center;
  gap: 16px;
  padding: 4px 0;
}

.dash__donut {
  position: relative;
  width: 112px;
  height: 112px;
  border-radius: 50%;
  mask: radial-gradient(circle, transparent 0 59%, #000 60%);
}

.dash__donut-center {
  position: absolute;
  inset: 0;
  display: grid;
  align-content: center;
  justify-items: center;

  b {
    font-size: 24px;
    line-height: 1.1;
    font-weight: 800;
  }

  i {
    font-size: 11.5px;
    font-style: normal;
    color: var(--u-text-3);
  }
}

.dash__legend {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 6px;
  margin: 0;
  padding: 0;
  font-size: 12.5px;
  color: var(--u-text-2);
  list-style: none;

  li {
    display: grid;
    grid-template-columns: 10px minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
  }

  b {
    font-variant-numeric: tabular-nums;
  }
}

.dash__legend-ico {
  width: 10px;
  height: 10px;
  border-radius: 3px;
}

// 快捷操作：上图标下文字的色块，一行两个等分
.dash__quick {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.dash__quick-btn {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  place-content: center;
  justify-items: center;
  gap: 6px;
  min-width: 0;
  padding: 12px 8px;
  border: 1px solid transparent;
  border-radius: 12px;
  font-size: 12.5px;
  color: var(--u-tone-text);
  text-decoration: none;
  background: var(--u-tone-soft);
  cursor: pointer;
  transition:
    box-shadow 0.16s,
    transform 0.16s;

  .el-icon {
    font-size: 18px;
    color: var(--u-tone);
  }

  &:focus-visible {
    outline: 2px solid var(--u-primary);
    outline-offset: 2px;
  }
}

.dash__app {
  display: inline-grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 10px;
}

.dash__app-text {
  display: grid;
  min-width: 0;

  b {
    overflow: hidden;
    font-size: 13.5px;
    font-weight: 650;
    line-height: 1.3;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  i {
    overflow: hidden;
    font-size: 11.5px;
    font-style: normal;
    line-height: 1.3;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.dash__lat {
  display: grid;
  grid-template-columns: 88px max-content;
  align-items: center;
  gap: 8px;

  :deep(.el-progress) {
    width: 88px;
  }

  :deep(.el-progress-bar__outer) {
    background-color: #e9ecf7;
  }
}

.dash__lat-fail {
  display: block;
  overflow: hidden;
  font-size: 12px;
  color: #be123c;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.dash__checked {
  font-size: 12.5px;
  color: var(--u-text-2);

  i {
    font-style: normal;
    color: var(--u-warning);
  }
}

@keyframes dash-pulse {
  0% {
    box-shadow: 0 0 0 0 rgb(34 197 94 / 55%);
  }

  70% {
    box-shadow: 0 0 0 7px rgb(34 197 94 / 0%);
  }

  100% {
    box-shadow: 0 0 0 0 rgb(34 197 94 / 0%);
  }
}

@media (hover: hover) {
  a.stat:hover,
  a.dash__quick-btn:hover {
    box-shadow: 0 8px 18px -10px var(--u-tone-glow);
    transform: translateY(-1px);
  }
}

@media (prefers-reduced-motion: reduce) {
  .dash__state-dot {
    animation: none;
  }
}
</style>
