<!-- 新增 / 编辑表单的右侧抽屉：字段区滚动，保存与取消固定在抽屉底部。有未保存的修改时，关闭前先确认。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {confirm} from '@/ui/feedback'

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    title: string
    saving?: boolean
    /** 抽屉宽度（像素） */
    width?: number
    /** 有未保存的修改：关闭前先确认 */
    dirty?: boolean
  }>(),
  {saving: false, width: 480, dirty: false},
)
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  /** 点了保存（或在本应由表单触发提交时） */
  submit: []
  /** 抽屉已经关上（动画结束）：页面在这里重置表单 */
  closed: []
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

/** 右上角的关闭按钮与 Esc */
async function beforeClose(done: () => void) {
  if (await mayClose()) done()
}

async function cancel() {
  if (await mayClose()) emit('update:modelValue', false)
}
</script>

<template>
  <el-drawer
    class="form-drawer"
    :model-value="modelValue"
    :title="title"
    :size="width"
    :close-on-click-modal="false"
    destroy-on-close
    :before-close="beforeClose"
    @update:model-value="emit('update:modelValue', $event)"
    @closed="emit('closed')"
  >
    <div class="form-drawer__body">
      <slot />
    </div>
    <div class="form-drawer__footer">
      <slot name="footer">
        <el-button :disabled="saving" @click="cancel">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="emit('submit')">{{
          t('common.save')
        }}</el-button>
      </slot>
    </div>
  </el-drawer>
</template>

<style scoped lang="scss">
.form-drawer {
  display: grid;
  grid-template-rows: minmax(0, 1fr) auto; // 字段区滚动 + 底部按钮固定；字段少时按钮也贴着底
  height: 100%;

  :deep(.el-drawer__header) {
    margin-bottom: 0;
    padding: 18px 20px 12px;
    border-bottom: 1px solid #eef0f8;

    .el-drawer__title {
      font-size: 16px;
      font-weight: 700;
    }
  }

  :deep(.el-drawer__body) {
    min-height: 0;
    padding: 0;
    overflow: hidden;
  }
}

.form-drawer__body {
  min-height: 0;
  padding: 16px 20px;
  overflow: auto;
  overscroll-behavior: contain; // 滚到头时不带动后面的页面
}

.form-drawer__footer {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  justify-content: end;
  gap: 10px;
  padding: 12px 20px;
  border-top: 1px solid #eef0f8;
  background: rgb(255 255 255 / 94%);

  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}
</style>
