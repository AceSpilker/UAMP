<!-- 授权验证表单（PC 与平板，Element Plus）：标题、单行大字号输入框（左侧钥匙图标）、提交按钮；失败原因就地显示在表单下方，不弹模态框。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {Key} from '@element-plus/icons-vue'
import {useViewProps} from '@/composables/useViewProps'
import type {VerifyFormState} from './VerifyForm'

defineOptions({inheritAttrs: false})
const props = defineProps<VerifyFormState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <el-form class="verify-form" label-position="top" @submit.prevent="state.submit()">
    <h1 class="verify-form__title">{{ t('portal.verify.title') }}</h1>
    <p class="verify-form__sub">{{ t('portal.verify.subtitle') }}</p>
    <el-form-item>
      <el-input
        :model-value="state.code"
        class="verify-form__input"
        size="large"
        name="code"
        autocomplete="off"
        autocapitalize="characters"
        :spellcheck="false"
        maxlength="40"
        :placeholder="t('portal.verify.placeholder')"
        :aria-label="t('portal.verify.codeLabel')"
        @update:model-value="state.onInput"
      >
        <template #prefix>
          <el-icon aria-hidden="true"><Key /></el-icon>
        </template>
      </el-input>
    </el-form-item>
    <div v-if="state.error" class="verify-form__error" role="alert">
      <p class="verify-form__error-text">{{ state.error }}</p>
      <p v-if="state.detail" class="verify-form__error-detail">{{ state.detail }}</p>
    </div>
    <el-button
      class="verify-form__submit"
      type="primary"
      native-type="submit"
      size="large"
      :loading="state.submitting"
      :disabled="!state.canSubmit"
    >
      {{ state.submitting ? t('portal.verify.submitting') : t('portal.verify.submit') }}
    </el-button>
    <p class="verify-form__help">{{ t('portal.verify.help') }}</p>
  </el-form>
</template>

<style scoped lang="scss">
.verify-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 4px;

  :deep(.el-form-item) {
    margin-bottom: 4px;
  }
}

.verify-form__title {
  margin: 4px 0 0;
  font-size: 22px;
  font-weight: 800;
}

.verify-form__sub {
  margin: 0 0 8px;
  font-size: 13.5px;
  color: var(--u-text-3);
}

.verify-form__input {
  :deep(.el-input__inner) {
    height: 48px;
    font-family: var(--u-font-mono);
    font-size: 16px;
    font-weight: 700;
    letter-spacing: 0.5px;
    text-transform: uppercase;
    color: #4338ca;
  }
}

.verify-form__error {
  margin-bottom: 8px;
  padding: 8px 12px;
  border: 1px solid #fecaca;
  border-radius: 10px;
  background: #fff1f2;
}

.verify-form__error-text {
  margin: 0;
  font-size: 13px;
  line-height: 1.5;
  color: #be123c;
}

.verify-form__error-detail {
  margin: 2px 0 0;
  font-size: 12.5px;
  line-height: 1.5;
  color: var(--u-text-2);
}

.verify-form__submit {
  width: 100%;
  height: 46px;
  border: 0;
  background: var(--u-gradient);
  box-shadow: 0 8px 18px -8px rgb(107 92 255 / 75%);
}

.verify-form__help {
  margin: 2px 0 0;
  font-size: 12.5px;
  text-align: center;
  color: var(--u-text-3);
}
</style>
