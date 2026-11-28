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
  <!-- u-drawer：全局统一的抽屉骨架（styles/_overlays.scss）。
       滚动只发生在 .el-drawer__body 一层，滚轮直接滚动。
       el-drawer 的根是 Teleport，scoped 样式够不到抽屉内部，
       抽屉骨架样式（header/body 的留白与滚动）都写在全局。 -->
  <el-drawer
    class="detail-drawer u-drawer"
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
    <div class="detail-drawer__content">
      <slot />
    </div>
  </el-drawer>
</template>

<style scoped lang="scss">
/* 标题区的排版：这是本组件自己的节点，scoped 生效；抽屉骨架（header/body 留白、
   滚动、footer）在 styles/_overlays.scss 的 .u-drawer 里统一。 */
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
  white-space: nowrap;
  text-overflow: ellipsis;
}

.detail-drawer__sub {
  overflow: hidden;
  font-size: 12.5px;
  font-style: normal;
  color: var(--u-text-3);
  white-space: nowrap;
  text-overflow: ellipsis;
}
</style>
