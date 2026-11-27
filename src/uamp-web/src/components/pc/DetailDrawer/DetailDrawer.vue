<!-- 详情抽屉：标题（可带一句说明）+ 内容区。详情、版本内容、发布详情都用它。 -->
<script setup lang="ts">
withDefaults(
  defineProps<{
    modelValue: boolean
    title: string
    /** 标题下面的一句说明 */
    subtitle?: string
    /** 抽屉宽度（像素） */
    width?: number
  }>(),
  {subtitle: '', width: 480},
)
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()
</script>

<template>
  <el-drawer
    class="detail-drawer"
    :model-value="modelValue"
    :size="width"
    destroy-on-close
    @update:model-value="emit('update:modelValue', $event)"
  >
    <template #header>
      <div class="detail-drawer__head">
        <b class="detail-drawer__title">{{ title }}</b>
        <i v-if="subtitle" class="detail-drawer__sub">{{ subtitle }}</i>
      </div>
    </template>
    <slot />
  </el-drawer>
</template>

<style scoped lang="scss">
.detail-drawer {
  :deep(.el-drawer__header) {
    margin-bottom: 0;
    padding: 18px 20px 12px;
    border-bottom: 1px solid #eef0f8;
  }

  :deep(.el-drawer__body) {
    padding: 16px 20px 20px;
    overscroll-behavior: contain; // 滚到头时不带动后面的页面
  }
}

.detail-drawer__head {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;
  min-width: 0;
}

.detail-drawer__title {
  overflow: hidden;
  font-size: 17px;
  font-weight: 800;
  text-overflow: ellipsis;
}

.detail-drawer__sub {
  font-size: 12.5px;
  font-style: normal;
  color: var(--u-text-3);
}
</style>
