<!-- 后台登录页（PC 与平板，Element Plus）：左右分栏——品牌区 + 登录表单；右上角语言切换，底部备案页脚 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {Lock, User} from '@element-plus/icons-vue'
import AuthShell from '@/components/pc/AuthShell/AuthShell.vue'
import {useViewProps} from '@/composables/useViewProps'
import type {LoginPageState} from './useLogin'

defineOptions({inheritAttrs: false})
const props = defineProps<LoginPageState>()
const {t} = useI18n()
const state = useViewProps(props)
</script>

<template>
  <AuthShell :hero-title="state.heroTitle" :hero-sub="state.heroSub" :features="state.features">
    <h1 class="login-page__title">{{ t('login.title') }}</h1>
    <p class="login-page__sub">{{ t('login.subtitle') }}</p>

    <el-alert
      v-if="state.error"
      class="login-page__error"
      type="error"
      show-icon
      :closable="false"
      :title="state.error"
      :description="state.detail || undefined"
      role="alert"
    />

    <el-form class="login-page__form" label-position="top" @submit.prevent="state.submit()">
      <el-form-item :label="t('common.username')">
        <el-input
          v-model="state.username"
          size="large"
          name="username"
          autocomplete="username"
          :placeholder="t('login.usernamePlaceholder')"
          :aria-label="t('common.username')"
        >
          <template #prefix
            ><el-icon><User /></el-icon
          ></template>
        </el-input>
      </el-form-item>
      <el-form-item :label="t('common.password')">
        <el-input
          v-model="state.password"
          size="large"
          name="password"
          type="password"
          show-password
          autocomplete="current-password"
          :placeholder="t('login.passwordPlaceholder')"
          :aria-label="t('common.password')"
        >
          <template #prefix
            ><el-icon><Lock /></el-icon
          ></template>
        </el-input>
      </el-form-item>
      <el-button
        class="login-page__submit"
        type="primary"
        native-type="submit"
        size="large"
        :loading="state.submitting"
        :disabled="!state.canSubmit"
      >
        {{ state.submitting ? t('login.submitting') : t('login.submit') }}
      </el-button>
    </el-form>
  </AuthShell>
</template>

<style scoped lang="scss">
.login-page__title {
  margin: 4px 0 0;
  font-size: 22px;
  font-weight: 800;
}

.login-page__sub {
  margin: 0 0 8px;
  font-size: 13.5px;
  color: var(--u-text-3);
}

.login-page__error {
  border-radius: 12px;
}

.login-page__form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);

  :deep(.el-form-item) {
    margin-bottom: 16px;
  }
}

.login-page__submit {
  width: 100%;
  height: 46px;
  margin-top: 4px;
  border: 0;
  background: var(--u-gradient);
  box-shadow: 0 8px 18px -8px rgb(107 92 255 / 75%);
}
</style>
