<!-- 错误日志尾部（手机）：行数步进器 + 刷新按钮 + 按级别着色的日志行。行分级复用骨架 LogViewer 的纯逻辑函数（不引入 Element Plus）。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {toLogLines} from '@/components/pc/LogViewer/LogViewer'

const props = withDefaults(
  defineProps<{
    /** 日志文本（各行以换行连接） */
    text: string
    /** 取多少行 */
    lines: number
    loading?: boolean
    truncated?: boolean
  }>(),
  {loading: false, truncated: false},
)

const emit = defineEmits<{
  'update:lines': [value: number]
  /** 点了刷新 */
  reload: []
}>()

const {t} = useI18n()

const rows = computed(() => toLogLines(props.text))
</script>

<template>
  <div class="ngxm-log">
    <div class="ngxm-log__head">
      <b>{{ t('monitor.nginx.sectionLog') }}</b>
      <span class="ngxm-log__note u-mono">{{ t('monitor.nginx.logLines', {n: lines}) }}</span>
    </div>
    <div class="ngxm-log__tools">
      <van-stepper
        :model-value="lines"
        integer
        :min="50"
        :max="1000"
        :step="50"
        @update:model-value="emit('update:lines', Number($event))"
      />
      <van-button size="small" plain icon="replay" :loading="loading" @click="emit('reload')">
        {{ t('common.refresh') }}
      </van-button>
    </div>
    <p v-if="truncated" class="ngxm-log__truncated">
      {{ t('monitor.nginx.logTruncated', {n: lines}) }}
    </p>
    <div class="ngxm-log__body">
      <van-loading v-if="loading" size="20" class="ngxm-log__loading" />
      <template v-if="rows.length > 0">
        <span
          v-for="(row, index) in rows"
          :key="index"
          class="ngxm-log__line u-mono"
          :class="`ngxm-log__line--${row.level}`"
        >
          {{ row.text }}
        </span>
      </template>
      <p v-else class="ngxm-log__empty">{{ t('component.logViewer.empty') }}</p>
    </div>
  </div>
</template>

<style scoped lang="scss">
.ngxm-log {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  margin: 10px 16px 0;
  padding: 12px;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 93%);
  box-shadow:
    0 1px 2px rgb(16 24 40 / 4%),
    0 14px 30px -26px rgb(76 81 191 / 50%);
}

.ngxm-log__head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 8px;
  font-size: 13.5px;
}

.ngxm-log__note {
  font-size: 11.5px;
  color: var(--u-text-3);
}

.ngxm-log__tools {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 8px;

  :deep(.van-stepper) {
    justify-self: start;
  }

  :deep(.van-button) {
    height: 36px;
  }
}

.ngxm-log__truncated {
  margin: 0;
  font-size: 12px;
  color: var(--u-warning);
}

.ngxm-log__body {
  position: relative;
  min-height: 160px;
  max-height: 300px;
  padding: 10px 12px;
  overflow: auto;
  overscroll-behavior: contain; // 滚到头时不带动后面的页面
  border-radius: 10px;
  background: #fbfcff;
  font-size: 11px;
  line-height: 1.8;
  color: var(--u-text-2);
}

.ngxm-log__loading {
  position: absolute;
  inset: 0;
  display: grid;
  place-content: center;
}

.ngxm-log__line {
  display: block;
  white-space: pre-wrap;
  overflow-wrap: anywhere;

  &--error {
    color: #be123c;
  }

  &--warn {
    color: #b45309;
  }
}

.ngxm-log__empty {
  margin: 0;
  color: var(--u-text-3);
  text-align: center;
}
</style>
