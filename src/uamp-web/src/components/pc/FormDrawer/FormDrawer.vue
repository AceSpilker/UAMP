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
  <!-- u-drawer：全局统一的抽屉骨架（styles/_overlays.scss）。
       滚动只发生在 .el-drawer__body 一层（高度由 Grid 行锁定，滚轮直接滚动）；
       按钮走 el-drawer 原生 #footer 槽，固定在抽屉底部。
       注意：el-drawer 的根是 Teleport，自身模板的 scoped 样式够不到抽屉内部，
       所有抽屉内部样式必须写在全局（:deep 在这里实际不生效）。 -->
  <el-drawer
    class="form-drawer u-drawer"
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
    <template #footer>
      <slot name="footer">
        <el-button :disabled="saving" @click="cancel">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="emit('submit')">{{
          t('common.save')
        }}</el-button>
      </slot>
    </template>
  </el-drawer>
</template>
