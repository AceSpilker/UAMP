<!-- 错误日志的底部弹层（手机）：行数选择 + 刷新；级别着色在本组件内实现（用项目 --u-* 颜色） -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import {LOG_LINE_OPTIONS, type NginxPageView} from './useNginxPage'

const props = defineProps<{state: NginxPageView}>()
const {t} = useI18n()
const s = useViewProps(props).state

/** Nginx 错误日志的一行：2026/11/25 21:30:00 [error] 123#0: ... */
const LEVEL_RE = /\[(emerg|alert|crit|error|warn|notice|info|debug)\]/i

type LogLevel = 'error' | 'warn' | 'info'

function levelOf(line: string): LogLevel {
  const hit = LEVEL_RE.exec(line)?.[1]?.toLowerCase()
  if (hit === 'emerg' || hit === 'alert' || hit === 'crit' || hit === 'error') return 'error'
  if (hit === 'warn') return 'warn'
  return 'info'
}

const rows = computed(() =>
  s.logText
    .replace(/\r\n?/g, '\n')
    .split('\n')
    .filter((line) => line !== '')
    .map((line) => ({text: line, level: levelOf(line)})),
)

const lineOptions = LOG_LINE_OPTIONS
const linesOpen = ref(false)

function pickLines(value: string) {
  s.setLogLines(Number(value))
  linesOpen.value = false
}
</script>

<template>
  <van-popup
    :show="s.logOpen"
    position="bottom"
    round
    closeable
    close-icon-position="top-left"
    class="ngxlog"
    :style="{maxHeight: '90%'}"
    @update:show="s.logOpen = $event"
  >
    <div class="ngxlog__title" role="heading" aria-level="2">{{ t('proxy.nginx.logTitle') }}</div>
    <div class="ngxlog__tools">
      <van-button size="small" plain type="primary" icon="arrow-down" @click="linesOpen = true">
        {{ t('component.logViewer.linesOption', {n: s.logLines}) }}
      </van-button>
      <van-button size="small" plain icon="replay" :loading="s.logLoading" @click="s.loadLog()">
        {{ t('common.refresh') }}
      </van-button>
    </div>
    <div v-if="rows.length > 0" class="ngxlog__body u-mono">
      <div
        v-for="(row, i) in rows"
        :key="i"
        class="ngxlog__line"
        :class="`ngxlog__line--${row.level}`"
      >
        {{ row.text }}
      </div>
    </div>
    <p v-else class="ngxlog__empty">{{ t('component.logViewer.empty') }}</p>

    <!-- 行数选择：底部动作面板 -->
    <van-action-sheet
      :show="linesOpen"
      :actions="
        lineOptions.map((n) => ({
          name: t('component.logViewer.linesOption', {n}),
          value: String(n),
        }))
      "
      close-on-click-action
      :cancel-text="t('common.cancel')"
      @select="pickLines(String(($event as {value?: string}).value ?? ''))"
      @cancel="linesOpen = false"
      @update:show="linesOpen = $event"
    />
  </van-popup>
</template>

<style scoped lang="scss">
.ngxlog {
  display: grid;
  grid-template-rows: auto auto minmax(0, 1fr);
  overflow: hidden;

  :deep(.van-popup__close-icon--top-left) {
    top: 15px;
    left: 14px;
    color: var(--u-text-3);
    font-size: 18px;
  }
}

.ngxlog__title {
  padding: 16px 44px 8px;
  font-size: 16px;
  font-weight: 800;
  text-align: center;
}

.ngxlog__tools {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  justify-content: start;
  gap: 10px;
  padding: 4px 16px 10px;
}

.ngxlog__body {
  min-height: 200px;
  margin: 0 16px;
  padding: 10px 12px calc(14px + env(safe-area-inset-bottom));
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--u-border);
  border-radius: 12px;
  background: #fbfcff;
  font-size: 11.5px;
  line-height: 1.8;
  color: var(--u-text-2);
}

.ngxlog__line {
  white-space: pre-wrap;
  overflow-wrap: anywhere;

  &--error {
    color: #be123c;
  }

  &--warn {
    color: #b45309;
  }
}

.ngxlog__empty {
  margin: 0;
  padding: 24px 16px calc(24px + env(safe-area-inset-bottom));
  font-size: 13px;
  color: var(--u-text-3);
  text-align: center;
}
</style>
