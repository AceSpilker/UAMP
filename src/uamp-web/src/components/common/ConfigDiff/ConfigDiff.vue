<!-- 配置版本对比：逐行并排标出新增、修改与删除。纯 HTML 表格，两端共用。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {diffLines, summarizeDiff} from './ConfigDiff'

const props = withDefaults(
  defineProps<{
    /** 旧版本内容 */
    oldText?: string | null
    /** 新版本内容 */
    newText?: string | null
    oldTitle?: string
    newTitle?: string
    /** 只显示有变化的行（及其前后各 2 行） */
    onlyChanges?: boolean
  }>(),
  {oldText: '', newText: '', oldTitle: '', newTitle: '', onlyChanges: false},
)

const {t} = useI18n()
const lines = computed(() => diffLines(props.oldText, props.newText))
const summary = computed(() => summarizeDiff(lines.value))

/** 只看变化时，保留发生变化的行与它前后各 2 行的上下文 */
const shown = computed(() => {
  if (!props.onlyChanges) return lines.value
  const all = lines.value
  const keep = new Set<number>()
  all.forEach((line, index) => {
    if (line.type === 'same') return
    for (let k = Math.max(0, index - 2); k <= Math.min(all.length - 1, index + 2); k++) keep.add(k)
  })
  const kept: number[] = [...keep].sort((x, y) => x - y)
  const result: (typeof all)[number][] = []
  kept.forEach((index, pos) => {
    // 与上一行之间有省略时，插入一个空行作分隔
    if (pos > 0 && index !== kept[pos - 1] + 1)
      result.push({type: 'same', text: '...', oldNo: null, newNo: null}) // 省略号：分隔两段不相邻的行
    result.push(all[index])
  })
  return result
})
</script>

<template>
  <div class="config-diff">
    <div class="config-diff__head">
      <span class="config-diff__side">{{ oldTitle }}</span>
      <span class="config-diff__side">{{ newTitle }}</span>
      <span class="config-diff__legend">
        <span class="config-diff__legend-item config-diff__legend-item--added">
          +{{ summary.added }}
        </span>
        <span class="config-diff__legend-item config-diff__legend-item--removed">
          -{{ summary.removed }}
        </span>
      </span>
    </div>
    <div class="config-diff__body">
      <table class="config-diff__table">
        <tbody>
          <tr v-for="(line, index) in shown" :key="index" :class="`config-diff__row--${line.type}`">
            <td class="config-diff__no">{{ line.oldNo ?? '' }}</td>
            <td class="config-diff__no">{{ line.newNo ?? '' }}</td>
            <td class="config-diff__sign">
              {{ line.type === 'added' ? '+' : line.type === 'removed' ? '-' : '' }}
            </td>
            <td class="config-diff__text">{{ line.text || ' ' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
    <p v-if="lines.length === 0" class="config-diff__empty">{{ t('common.noData') }}</p>
  </div>
</template>

<style scoped lang="scss">
.config-diff {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  min-width: 0;
}

.config-diff__head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;
  font-size: 12.5px;
  color: var(--u-text-3);
}

.config-diff__legend {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  gap: 10px;
  font-weight: 600;
}

.config-diff__legend-item {
  &--added {
    color: var(--u-success);
  }

  &--removed {
    color: var(--u-danger);
  }
}

.config-diff__body {
  min-width: 0;
  overflow: auto;
  overscroll-behavior: contain;
  border: 1px solid var(--u-border);
  border-radius: 12px;
  background: var(--u-bg-container);
}

.config-diff__table {
  width: 100%;
  border-collapse: collapse;
  font-family: var(--u-font-mono);
  font-size: 12px;
  line-height: 1.7;
}

.config-diff__no {
  position: sticky;
  left: 0;
  width: 1%;
  padding: 0 8px;
  color: var(--u-text-3);
  text-align: right;
  white-space: nowrap;
  background: var(--u-bg-container);
  user-select: none;
}

.config-diff__sign {
  width: 1%;
  padding: 0 4px 0 8px;
  white-space: nowrap;
  user-select: none;
}

.config-diff__text {
  padding: 0 12px 0 0;
  white-space: pre;
}

.config-diff__row {
  &--added > td {
    color: #166534;
    background: #f0fdf4;
  }

  &--added > .config-diff__sign {
    color: var(--u-success);
    font-weight: 700;
  }

  &--removed > td {
    color: #991b1b;
    background: #fef2f2;
  }

  &--removed > .config-diff__sign {
    color: var(--u-danger);
    font-weight: 700;
  }
}

.config-diff__empty {
  margin: 0;
  padding: 16px;
  font-size: 13px;
  color: var(--u-text-3);
  text-align: center;
}
</style>
