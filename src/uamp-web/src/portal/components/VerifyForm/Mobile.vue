<!-- 授权验证表单（手机，Vant）：只保留标题与一句说明，把首屏留给表单。输入框与按钮 44px 高，输入框字号不小于 16px。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import type {VerifyFormState} from './VerifyForm'

defineOptions({inheritAttrs: false})
const props = defineProps<VerifyFormState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <van-form class="verify-form" @submit="state.submit()">
    <h1 class="verify-form__title">{{ t('portal.verify.title') }}</h1>
    <p class="verify-form__sub">{{ t('portal.verify.subtitle') }}</p>
    <van-cell-group inset class="verify-form__group">
      <van-field
        :model-value="state.code"
        name="code"
        autocomplete="off"
        autocapitalize="characters"
        :spellcheck="false"
        maxlength="40"
        :placeholder="t('portal.verify.placeholder')"
        :aria-label="t('portal.verify.codeLabel')"
        class="verify-form__field"
        @update:model-value="state.onInput"
      >
        <template #left-icon>
          <!-- 钥匙图标（Vant 内置图标里没有 key，用内联 SVG） -->
          <svg
            viewBox="0 0 16 16"
            width="16"
            height="16"
            aria-hidden="true"
            class="verify-form__key"
          >
            <circle cx="5" cy="8" r="2.6" fill="none" stroke="currentColor" stroke-width="1.5" />
            <path
              d="M7.6 8h6M11.2 8v2.4M13.2 8v1.6"
              fill="none"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linecap="round"
            />
          </svg>
        </template>
      </van-field>
    </van-cell-group>
    <div v-if="state.error" class="verify-form__error" role="alert">
      <p class="verify-form__error-text">{{ state.error }}</p>
      <p v-if="state.detail" class="verify-form__error-detail">{{ state.detail }}</p>
    </div>
    <van-button
      class="verify-form__submit"
      type="primary"
      block
      native-type="submit"
      :loading="state.submitting"
      :disabled="!state.canSubmit"
    >
      {{ state.submitting ? t('portal.verify.submitting') : t('portal.verify.submit') }}
    </van-button>
    <p class="verify-form__help">{{ t('portal.verify.help') }}</p>
  </van-form>
</template>

<style scoped lang="scss">
.verify-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;

  &__title {
    margin: 0;
    font-size: 21px;
    font-weight: 800;
  }

  &__sub {
    margin: -6px 0 0;
    font-size: 13px;
    line-height: 1.7;
    color: var(--u-text-2);
  }

  &__group {
    margin: 0;
    overflow: hidden;
    border: 1px solid #eef0f8;
    border-radius: 14px;
  }

  &__field {
    padding: 12px 14px;
    border-radius: 14px;
    background: #f6f7fd;

    :deep(.van-field__control) {
      height: 24px;
      font-family: var(--u-font-mono);
      font-size: 16px;
      font-weight: 700;
      letter-spacing: 0.3px;
    }
  }

  &__key {
    display: block;
    color: var(--u-text-3);
  }

  &__error {
    padding: 9px 12px;
    border-radius: 12px;
    font-size: 13px;
    line-height: 1.5;
    color: #be123c;
    background: #ffe9ec;
  }

  &__error-text {
    margin: 0;
  }

  &__error-detail {
    margin: 2px 0 0;
    color: var(--u-text-2);
  }

  &__submit {
    height: 44px;
  }

  &__help {
    margin: 0;
    font-size: 12.5px;
    text-align: center;
    color: var(--u-text-3);
  }
}
</style>
