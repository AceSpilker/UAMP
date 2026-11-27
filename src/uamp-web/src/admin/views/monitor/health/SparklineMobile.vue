<!-- 最近 12 次检查的柱状小图（手机）：柱高按耗时占满刻度（3 秒）的比例，异常那次是红色；纯 CSS 实现，无图表库。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'

export interface SparkPoint {
  status: string
  latency_ms: number | null
}

const props = withDefaults(
  defineProps<{
    /** 最近 12 次检查（接口给的是新的在前，这里按时间正序画：旧在左、新在右） */
    points: SparkPoint[]
    /** 大尺寸（检查记录弹层里的趋势图）：更高、柱宽自适应 */
    large?: boolean
  }>(),
  {large: false},
)

const {t} = useI18n()

const LATENCY_SCALE = 3000

const ordered = computed(() => [...props.points].reverse())

function barHeight(point: SparkPoint): string {
  const ms = point.latency_ms ?? 0
  const pct = Math.min(100, Math.max(8, Math.round((ms / LATENCY_SCALE) * 100)))
  return `${pct}%`
}
</script>

<template>
  <span v-if="ordered.length === 0" class="sparkline sparkline--empty">{{ t('common.none') }}</span>
  <span
    v-else
    class="sparkline"
    :class="{'sparkline--large': large}"
    role="img"
    :aria-label="t('monitor.health.trend')"
  >
    <i
      v-for="(point, index) in ordered"
      :key="index"
      class="sparkline__bar"
      :class="{'sparkline__bar--bad': point.status === 'unhealthy'}"
      :style="{height: barHeight(point)}"
    ></i>
  </span>
</template>

<style scoped lang="scss">
.sparkline {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr); // 手机上柱宽随卡片宽度自适应
  align-items: end;
  gap: 2px;
  width: 100%;
  height: 32px;

  &--large {
    height: 72px;
    padding: 8px 10px;
    border: 1px solid #eceefa;
    border-radius: 10px;
    background: #f8f9ff;
  }

  &--empty {
    grid-auto-columns: unset;
    width: auto;
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__bar {
    border-radius: 2px;
    background: #34d399;

    &--bad {
      background: #f87171;
    }
  }
}
</style>
