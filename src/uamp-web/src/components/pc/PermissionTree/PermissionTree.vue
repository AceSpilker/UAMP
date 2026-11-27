<!-- 权限点树（角色编辑用）：模块 → 资源 → 权限点，父子联动。勾选结果是一组权限点（字符串数组）。 -->
<script setup lang="ts">
import {computed, nextTick, useTemplateRef, watch} from 'vue'
import {useI18n} from 'vue-i18n'
import type {PermissionCatalog} from '@/types'
import {buildPermissionTree} from './PermissionTree'

/** el-tree 实例里用到的两个方法 */
interface TreeApi {
  setCheckedKeys: (keys: Array<string | number>) => void
  getCheckedKeys: (leafOnly?: boolean) => Array<string | number>
}

const props = withDefaults(
  defineProps<{
    /** 已勾选的权限点 */
    modelValue: string[]
    catalog: PermissionCatalog | null
    disabled?: boolean
  }>(),
  {disabled: false},
)
const emit = defineEmits<{
  'update:modelValue': [codes: string[]]
}>()

const {t} = useI18n()
const tree = useTemplateRef<TreeApi>('tree')
// el-tree 没有整体的 disabled：只读时把每个叶子节点标成禁用
const data = computed(() => buildPermissionTree(props.catalog, props.disabled))

// 外部的值变了（打开编辑抽屉时回填）：同步到树上
watch(
  [() => props.modelValue, tree],
  async () => {
    await nextTick()
    tree.value?.setCheckedKeys(props.modelValue)
  },
  {immediate: true},
)

function onChange() {
  // 只取叶子节点：模块与资源节点不是权限点
  emit('update:modelValue', tree.value?.getCheckedKeys(true).map(String) ?? [])
}
</script>

<template>
  <div class="permission-tree">
    <p v-if="data.length === 0" class="permission-tree__empty">
      {{ t('component.permission.empty') }}
    </p>
    <el-tree
      v-else
      ref="tree"
      class="permission-tree__el"
      :data="data"
      node-key="key"
      show-checkbox
      default-expand-all
      :props="{label: 'label', children: 'children', disabled: 'disabled'}"
      @check="onChange"
    />
  </div>
</template>

<style scoped lang="scss">
.permission-tree {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  width: 100%;

  &__empty {
    margin: 0;
    padding: 16px;
    font-size: 13px;
    color: var(--u-text-3);
    text-align: center;
    border: 1px dashed var(--u-border);
    border-radius: 12px;
  }

  &__el {
    --el-tree-node-hover-bg-color: #eff2ff;

    :deep(.el-tree-node__content) {
      height: 34px;
      border-radius: 8px;
    }
  }
}
</style>
