<!-- 系统参数的值编辑器（PC，表格"值"列里按 value_type 渲染）：bool 开关、int 数字、json 文本（每行一项）、string 输入 / 可选值下拉。
     组件内部按类型取值 / 回传，避免父层的联合类型直接绑到组件库的 v-model 上。 -->
<script setup lang="ts">
import {computed} from 'vue'
import type {ConfigItem} from '@/types'
import type {DraftValue} from './useSystemConfig'

const props = withDefaults(
  defineProps<{
    item: ConfigItem
    /** 草稿里的当前值（类型与 value_type 对应；json 是文本） */
    value: DraftValue
    disabled?: boolean
    /** int 的取值范围（文档内置），下拉的可选值 */
    min?: number
    max?: number
    choices?: string[]
  }>(),
  {disabled: false, min: undefined, max: undefined, choices: () => []},
)

const emit = defineEmits<{
  'update:value': [value: unknown]
}>()

const isBool = computed(() => props.item.value_type === 'bool')
const isInt = computed(() => props.item.value_type === 'int')
const isJson = computed(() => props.item.value_type === 'json')

/** bool 的只读展示（只读参数不用开关） */
const boolText = computed(() => (props.value ? 'true' : 'false'))

// 各类型的取值 / 回传：内部收敛成单类型，再交给父层存进草稿
const boolModel = computed<boolean>({
  get: () => Boolean(props.value),
  set: (value) => emit('update:value', value),
})

const intModel = computed<number | null>({
  get: () => {
    const num = Number(props.value)
    return Number.isFinite(num) && props.value !== '' ? num : null
  },
  set: (value) => emit('update:value', value),
})

const textModel = computed<string>({
  get: () => String(props.value ?? ''),
  set: (value) => emit('update:value', value),
})
</script>

<template>
  <!-- bool：开关；只读时只显示 true / false -->
  <el-switch v-if="isBool && !disabled" v-model="boolModel" :aria-label="item.label" />
  <span v-else-if="isBool" class="cfgv__mono">{{ boolText }}</span>

  <!-- int：数字输入，带文档化的取值范围 -->
  <el-input-number
    v-else-if="isInt && !disabled"
    v-model="intModel"
    class="cfgv__int"
    :min="min"
    :max="max"
    :step="1"
    controls-position="right"
    :aria-label="item.label"
  />
  <span v-else-if="isInt" class="cfgv__mono">{{ textModel || '—' }}</span>

  <!-- string 有可选值：下拉 -->
  <el-select
    v-else-if="choices.length > 0 && !disabled"
    v-model="textModel"
    class="cfgv__select"
    :aria-label="item.label"
  >
    <el-option v-for="choice in choices" :key="choice" :label="choice" :value="choice" />
  </el-select>

  <!-- json：每行一项的文本（只读的 json 是格式化文本） -->
  <el-input
    v-else-if="isJson"
    v-model="textModel"
    type="textarea"
    :rows="2"
    :readonly="disabled"
    class="cfgv__json"
  />

  <!-- 其余 string：单行输入 -->
  <el-input v-else v-model="textModel" :readonly="disabled" />
</template>

<style scoped lang="scss">
.cfgv {
  &__int {
    width: 150px;
  }

  &__select {
    width: 100%;
  }

  &__json {
    width: 100%;

    :deep(.el-textarea__inner) {
      font-family: var(--u-font-mono);
      font-size: 12.5px;
    }
  }

  &__mono {
    font-family: var(--u-font-mono);
    font-size: 12.5px;
    color: var(--u-text-2);
  }
}
</style>
