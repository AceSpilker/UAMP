<!-- Nginx 状态卡：后台侧边导航底部的一张小卡。运行中时带一个呼吸的绿点，下面一行是当前生效的版本与待发布的变更数。
     Agent 不可达时显示"状态未知"，不沿用旧值。数据来自后台全局状态（每 60 秒轮询）。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {useAdminAppStore} from '@/admin/stores/app'

const {t} = useI18n()
const app = useAdminAppStore()

type State = 'running' | 'stopped' | 'unknown'
const TITLE_KEY: Record<State, string> = {
  running: 'component.nginxCard.title',
  stopped: 'component.nginxCard.stopped',
  unknown: 'component.nginxCard.unknown',
}

const state = computed<State>(() => {
  const nginx = app.nginx
  if (!nginx || !nginx.reachable) return 'unknown'
  return nginx.running ? 'running' : 'stopped'
})
const title = computed(() => t(TITLE_KEY[state.value]))
const detail = computed(() => {
  const nginx = app.nginx
  if (!nginx || !nginx.reachable) return t('dashboard.agentUnreachable')
  if (nginx.current_version === null) return t('component.nginxCard.noVersion')
  const pending = app.pendingChanges
  return t('component.nginxCard.pending', {
    version: t('common.version', {version: nginx.current_version}),
    changes: t('dashboard.pendingChanges', {n: pending}),
  })
})
</script>

<template>
  <div class="nginx-card" :class="`nginx-card--${state}`">
    <span class="nginx-card__dot" aria-hidden="true"></span>
    <b class="nginx-card__title">{{ title }}</b>
    <i class="nginx-card__detail">{{ detail }}</i>
  </div>
</template>

<style scoped lang="scss">
.nginx-card {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 3px 8px;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid #e4dcff;
  border-radius: 12px;
  background: linear-gradient(135deg, #fff, #f1ecff);

  &--stopped {
    border-color: #fecaca;
    background: linear-gradient(135deg, #fff, #fee2e2);

    .nginx-card__dot {
      background: var(--u-danger);
      animation: none;
    }
  }

  &--unknown {
    border-color: #fde68a;
    background: linear-gradient(135deg, #fff, #fef3c7);

    .nginx-card__dot {
      background: var(--u-warning);
      animation: none;
    }
  }
}

.nginx-card__dot {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--u-success);
  animation: nginx-card-pulse 2s ease-out infinite;
}

.nginx-card__title {
  min-width: 0;
  overflow: hidden;
  font-size: 12.5px;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.nginx-card__detail {
  grid-column: 1 / -1;
  overflow: hidden;
  font-size: 11.5px;
  font-style: normal;
  color: var(--u-text-3);
  white-space: nowrap;
  text-overflow: ellipsis;
}

@keyframes nginx-card-pulse {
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

// 动画只给不偏好动效的用户关掉
@media (prefers-reduced-motion: reduce) {
  .nginx-card__dot {
    animation: none;
  }
}
</style>
