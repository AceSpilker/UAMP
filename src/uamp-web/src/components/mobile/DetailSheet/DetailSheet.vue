<!-- 详情的底部弹层：标题（可带一句说明）+ 可滚动的内容。详情、版本内容、发布详情都用它。 -->
<script setup lang="ts">
withDefaults(
  defineProps<{
    modelValue: boolean
    title: string
    subtitle?: string
  }>(),
  {subtitle: ''},
)
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
}>()
</script>

<template>
  <van-popup
    :show="modelValue"
    position="bottom"
    round
    closeable
    close-icon-position="top-left"
    class="detail-sheet"
    :style="{maxHeight: '94%'}"
    @update:show="emit('update:modelValue', $event)"
  >
    <div class="detail-sheet__head" role="heading" aria-level="2">
      <b class="detail-sheet__title">{{ title }}</b>
      <i v-if="subtitle" class="detail-sheet__sub">{{ subtitle }}</i>
    </div>
    <div class="detail-sheet__body">
      <slot />
    </div>
  </van-popup>
</template>

<style scoped lang="scss">
.detail-sheet {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  overflow: hidden;

  :deep(.van-popup__close-icon--top-left) {
    top: 15px;
    left: 14px;
    color: var(--u-text-3);
    font-size: 18px;
  }
}

.detail-sheet__head {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;
  min-width: 0;
  padding: 16px 44px 10px;
}

.detail-sheet__title {
  overflow: hidden;
  font-size: 16px;
  font-weight: 800;
  text-overflow: ellipsis;
}

.detail-sheet__sub {
  overflow: hidden;
  font-size: 12.5px;
  font-style: normal;
  color: var(--u-text-3);
  text-overflow: ellipsis;
}

.detail-sheet__body {
  min-height: 0;
  padding: 0 16px calc(16px + env(safe-area-inset-bottom));
  overflow: auto;
  overscroll-behavior: contain; // 滚到头时不带动后面的页面
}
</style>
