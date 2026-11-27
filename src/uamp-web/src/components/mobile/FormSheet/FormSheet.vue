<!-- 新增 / 编辑表单的底部弹层：字段区滚动，保存与取消固定在弹层底部并避开 Home 条。高度不超过屏幕的 94%。
     弹层就渲染在页面里，不传送到 body。有未保存的修改时，关闭前先确认。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {confirm} from '@/ui/feedback'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title: string
    saving?: boolean
    /** 有未保存的修改：关闭前先确认 */
    dirty?: boolean
    /** 保存按钮的文字，默认"保存" */
    submitText?: string
  }>(),
  {saving: false, dirty: false, submitText: ''},
)
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  /** 点了保存 */
  submit: []
}>()

const {t} = useI18n()

/** 有未保存的修改时先问一句；返回是否可以关闭 */
async function mayClose(): Promise<boolean> {
  if (!props.dirty) return true
  return confirm({
    title: t('common.unsavedTitle'),
    message: t('common.unsavedConfirm'),
    confirmText: t('common.discard'),
    cancelText: t('common.cancel'),
    danger: true,
  })
}

async function onUpdate(show: boolean) {
  if (show) {
    emit('update:modelValue', true)
    return
  }
  if (await mayClose()) emit('update:modelValue', false)
}

async function cancel() {
  if (await mayClose()) emit('update:modelValue', false)
}
</script>

<template>
  <van-popup
    :show="modelValue"
    position="bottom"
    round
    closeable
    close-icon-position="top-left"
    class="form-sheet"
    :style="{maxHeight: '94%'}"
    @update:show="onUpdate"
  >
    <div class="form-sheet__title" role="heading" aria-level="2">{{ title }}</div>
    <div class="form-sheet__body">
      <slot />
    </div>
    <div class="form-sheet__foot">
      <slot name="foot">
        <van-button :disabled="saving" @click="cancel">{{ t('common.cancel') }}</van-button>
        <van-button type="primary" :loading="saving" @click="emit('submit')">
          {{ submitText || t('common.save') }}
        </van-button>
      </slot>
    </div>
  </van-popup>
</template>

<style scoped lang="scss">
.form-sheet {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  overflow: hidden;

  :deep(.van-popup__close-icon--top-left) {
    top: 15px;
    left: 14px;
    color: var(--u-text-3);
    font-size: 18px;
  }
}

.form-sheet__title {
  padding: 16px 44px 10px;
  font-size: 16px;
  font-weight: 800;
  text-align: center;
}

.form-sheet__body {
  min-height: 0;
  padding: 4px 16px 12px;
  overflow: auto;
  overscroll-behavior: contain; // 滚到头时不带动后面的页面
}

.form-sheet__foot {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: minmax(0, 1fr);
  gap: 10px;
  padding: 12px 16px calc(14px + env(safe-area-inset-bottom));
  border-top: 1px solid #eef0f8;

  :deep(.van-button) {
    height: 44px; // 保存这类主要操作 44px
  }
}
</style>
