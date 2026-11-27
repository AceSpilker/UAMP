<!-- 日志尾部查看（错误日志）：选行数、刷新、自动滚动到底部；按级别给行着色。 -->
<script setup lang="ts">
import {computed, nextTick, useTemplateRef, watch} from 'vue'
import {useI18n} from 'vue-i18n'
import {LOG_LINES_OPTIONS, toLogLines} from './LogViewer'

const props = withDefaults(
  defineProps<{
    /** 日志文本 */
    content: string
    loading?: boolean
    /** 取多少行 */
    lines?: number
    /** 自动滚动到底部 */
    follow?: boolean
    /** 内容区的最大高度 */
    maxHeight?: string
  }>(),
  {loading: false, lines: 200, follow: false, maxHeight: '420px'},
)
const emit = defineEmits<{
  'update:lines': [value: number]
  /** 点了刷新 */
  reload: []
  'update:follow': [value: boolean]
}>()

const {t} = useI18n()
const body = useTemplateRef<HTMLElement>('body')
const rows = computed(() => toLogLines(props.content))
const lineOptions = computed(() =>
  LOG_LINES_OPTIONS.map((n) => ({value: n, label: t('component.logViewer.linesOption', {n})})),
)

async function scrollToBottom() {
  await nextTick()
  const el = body.value
  if (el) el.scrollTop = el.scrollHeight
}

// 内容更新时，开着自动滚动就滚到底部
watch([rows, () => props.follow], () => {
  if (props.follow) void scrollToBottom()
})
</script>

<template>
  <div class="log-viewer">
    <div class="log-viewer__tools">
      <label class="log-viewer__label">
        <span>{{ t('component.logViewer.lines') }}</span>
        <el-select
          :model-value="lines"
          size="small"
          class="log-viewer__select"
          @update:model-value="emit('update:lines', $event)"
        >
          <el-option
            v-for="item in lineOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </label>
      <el-checkbox
        :model-value="follow"
        :aria-label="t('component.logViewer.follow')"
        @update:model-value="emit('update:follow', $event)"
      >
        {{ t('component.logViewer.follow') }}
      </el-checkbox>
      <el-button size="small" :loading="loading" @click="emit('reload')">{{
        t('common.refresh')
      }}</el-button>
    </div>
    <div ref="body" v-loading="loading" class="log-viewer__body u-mono" :style="{maxHeight}">
      <template v-if="rows.length > 0">
        <div
          v-for="(row, index) in rows"
          :key="index"
          class="log-viewer__line"
          :class="`log-viewer__line--${row.level}`"
        >
          {{ row.text }}
        </div>
      </template>
      <p v-else class="log-viewer__empty">{{ t('component.logViewer.empty') }}</p>
    </div>
  </div>
</template>

<style scoped lang="scss">
.log-viewer {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  min-width: 0;
}

.log-viewer__tools {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 14px;
}

.log-viewer__label {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 8px;
  font-size: 13px;
  color: var(--u-text-2);
}

.log-viewer__select {
  width: 120px;
}

.log-viewer__body {
  min-height: 160px;
  padding: 12px 14px;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--u-border);
  border-radius: 12px;
  background: #fbfcff;
  font-size: 12px;
  line-height: 1.8;
  color: var(--u-text-2);
}

.log-viewer__line {
  white-space: pre;

  &--error {
    color: #be123c;
  }

  &--warn {
    color: #b45309;
  }
}

.log-viewer__empty {
  margin: 0;
  color: var(--u-text-3);
  font-family: var(--u-font);
  text-align: center;
}
</style>
