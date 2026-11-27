<!-- 应用树（授权分配用）：按分组展示应用，勾选结果是应用 id 数组。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import type {AppTreeGroup} from '@/utils/appTree'
import {buildAppTree, onlyAppIds} from '@/utils/appTree'

const props = withDefaults(
  defineProps<{
    modelValue: number[]
    groups: AppTreeGroup[]
    disabled?: boolean
    /** 占位提示 */
    placeholder?: string
  }>(),
  {disabled: false, placeholder: ''},
)
const emit = defineEmits<{
  'update:modelValue': [ids: number[]]
}>()

const {t} = useI18n()
const data = computed(() => buildAppTree(props.groups))
// 树节点的字段名：应用 id 既当节点的键，也当选中后拿到的值（TreeOptionProps 的类型里没列 value，这里单独声明）
const treeProps: {value: string; label: string; children: string} = {
  value: 'id',
  label: 'name',
  children: 'apps',
}

function onChange(value: Array<number | string>) {
  emit('update:modelValue', onlyAppIds(value))
}
</script>

<template>
  <el-tree-select
    :model-value="modelValue"
    :data="data"
    :props="treeProps"
    node-key="id"
    show-checkbox
    multiple
    :check-strictly="false"
    filterable
    clearable
    collapse-tags
    collapse-tags-tooltip
    :max-collapse-tags="2"
    :disabled="disabled"
    :placeholder="placeholder || t('component.appPicker.searchPlaceholder')"
    :render-after-expand="false"
    class="app-tree-select"
    @update:model-value="onChange"
  />
</template>

<style scoped lang="scss">
.app-tree-select {
  width: 100%;
}
</style>
