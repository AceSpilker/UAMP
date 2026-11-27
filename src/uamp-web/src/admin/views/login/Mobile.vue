<!-- 后台登录页（手机，Vant）：上下排列的标题与表单（标签在左的输入格），输入框与按钮 44px 高，一屏内完成输入。
     密码格右侧有可见/隐藏切换。 -->
<script setup lang="ts">
import {ref} from 'vue'
import {useI18n} from 'vue-i18n'
import AuthShell from '@/components/mobile/AuthShell/AuthShell.vue'
import {useViewProps} from '@/composables/useViewProps'
import type {LoginPageState} from './useLogin'

defineOptions({inheritAttrs: false})
const props = defineProps<LoginPageState>()
const {t} = useI18n()
const state = useViewProps(props)

const showPassword = ref(false)
</script>

<template>
  <AuthShell>
    <h1 class="login-page__title">{{ t('login.title') }}</h1>
    <p class="login-page__sub">{{ t('login.subtitle') }}</p>

    <div v-if="state.error" class="login-page__error" role="alert">
      <van-icon name="warning-o" class="login-page__error-icon" aria-hidden="true" />
      <span>
        <b>{{ state.error }}</b>
        <i v-if="state.detail">{{ state.detail }}</i>
      </span>
    </div>

    <van-form class="login-page__form" label-width="72px" @submit="state.submit()">
      <van-cell-group inset class="login-page__group">
        <van-field
          v-model="state.username"
          name="username"
          autocomplete="username"
          :label="t('common.username')"
          :placeholder="t('login.usernamePlaceholder')"
          clearable
        />
        <van-field
          v-model="state.password"
          name="password"
          :type="showPassword ? 'text' : 'password'"
          autocomplete="current-password"
          :label="t('common.password')"
          :placeholder="t('login.passwordPlaceholder')"
          :right-icon="showPassword ? 'eye-o' : 'closed-eye'"
          @click-right-icon="showPassword = !showPassword"
        />
      </van-cell-group>
      <van-button
        class="login-page__submit"
        type="primary"
        block
        native-type="submit"
        :loading="state.submitting"
        :disabled="!state.canSubmit"
      >
        {{ state.submitting ? t('login.submitting') : t('login.submit') }}
      </van-button>
    </van-form>
  </AuthShell>
</template>

<style scoped lang="scss">
.login-page__title {
  margin: 0;
  font-size: 21px;
  font-weight: 800;
}

.login-page__sub {
  margin: -6px 0 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--u-text-2);
}

.login-page__error {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: start;
  gap: 6px;
  padding: 9px 12px;
  border-radius: 12px;
  font-size: 13px;
  line-height: 1.5;
  color: #be123c;
  background: #ffe9ec;

  b {
    display: block;
    font-weight: 600;
  }

  i {
    display: block;
    color: var(--u-text-2);
    font-style: normal;
  }
}

.login-page__error-icon {
  margin-top: 2px;
  font-size: 16px;
}

.login-page__form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
}

.login-page__group {
  margin: 0;
  overflow: hidden;
  border: 1px solid #eef0f8;
  border-radius: 14px;

  :deep(.van-field__control) {
    min-height: 24px;

    // 手机硬规则：输入框字号不小于 16px，iOS 聚焦才不会自动放大页面
    font-size: 16px;
  }
}

.login-page__submit {
  height: 44px;
}
</style>
