<!-- 手机后台导航弹层的底部：当前管理员一行 + 个人信息、修改密码、退出登录三个按钮。
     个人信息与修改密码是从底部弹出的弹层（渲染在导航弹层里面，层级更高）。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useAccountActions} from '@/admin/composables/useAccountActions'

const {t} = useI18n()
const {user, profileOpen, password, loggingOut, logout} = useAccountActions()
const {
  open: passwordOpen,
  saving: passwordSaving,
  form,
  errors,
  error,
  canSubmit,
  show: showPassword,
  close: closePassword,
  submit: submitPassword,
} = password
</script>

<template>
  <div class="admin-actions">
    <div class="admin-actions__user">
      <span class="admin-actions__avatar" aria-hidden="true">{{ user.initial }}</span>
      <span class="admin-actions__name">{{ user.displayName }}</span>
      <van-tag v-if="user.isSuperuser" plain type="primary">{{ t('common.superAdmin') }}</van-tag>
    </div>
    <div class="admin-actions__buttons">
      <van-button size="small" @click="profileOpen = true">{{ t('common.profile') }}</van-button>
      <van-button size="small" @click="showPassword()">{{ t('common.changePassword') }}</van-button>
      <van-button size="small" type="danger" plain :loading="loggingOut" @click="logout()">{{
        t('common.logout')
      }}</van-button>
    </div>
  </div>

  <!-- 个人信息 -->
  <van-popup
    :show="profileOpen"
    position="bottom"
    round
    closeable
    class="admin-actions__popup"
    :style="{maxHeight: '80%'}"
    @update:show="profileOpen = $event"
  >
    <p class="admin-actions__title" role="heading" aria-level="2">{{ t('common.profile') }}</p>
    <van-cell-group inset>
      <van-cell :title="t('common.username')" :value="user.username" />
      <van-cell :title="t('common.displayName')" :value="user.displayName" />
      <van-cell
        :title="t('common.superAdmin')"
        :value="user.isSuperuser ? t('common.yes') : t('common.no')"
      />
      <van-cell
        :title="t('common.permissionCount', {n: user.permissions.size})"
        :value="String(user.permissions.size)"
      />
    </van-cell-group>
  </van-popup>

  <!-- 修改密码 -->
  <van-popup
    :show="passwordOpen"
    position="bottom"
    round
    closeable
    close-icon-position="top-left"
    class="admin-actions__popup admin-actions__popup--form"
    :style="{maxHeight: '94%'}"
    @update:show="!$event && closePassword()"
  >
    <p class="admin-actions__title" role="heading" aria-level="2">
      {{ t('common.changePassword') }}
    </p>
    <div class="admin-actions__form">
      <van-cell-group inset>
        <van-field
          v-model="form.old_password"
          type="password"
          :label="t('login.password.old')"
          :placeholder="t('login.password.oldPlaceholder')"
          :error-message="errors.old_password"
          autocomplete="current-password"
          clearable
        />
        <van-field
          v-model="form.new_password"
          type="password"
          :label="t('login.password.new')"
          :placeholder="t('login.password.newPlaceholder')"
          :error-message="errors.new_password"
          autocomplete="new-password"
        />
        <van-field
          v-model="form.confirm_password"
          type="password"
          :label="t('login.password.confirm')"
          :placeholder="t('login.password.confirmPlaceholder')"
          :error-message="errors.confirm_password"
          autocomplete="new-password"
        />
      </van-cell-group>
      <p class="admin-actions__hint">{{ t('login.password.rule') }}</p>
      <p v-if="error" class="admin-actions__error" role="alert">{{ error }}</p>
    </div>
    <div class="admin-actions__foot">
      <van-button :disabled="passwordSaving" @click="closePassword()">{{
        t('common.cancel')
      }}</van-button>
      <van-button
        type="primary"
        :loading="passwordSaving"
        :disabled="!canSubmit"
        @click="submitPassword()"
      >
        {{ t('common.save') }}
      </van-button>
    </div>
  </van-popup>
</template>

<style scoped lang="scss">
.admin-actions {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;

  &__user {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    padding: 0 4px;
    font-size: 13.5px;
    font-weight: 650;
  }

  &__avatar {
    display: inline-grid;
    place-content: center;
    width: 34px;
    height: 34px;
    border-radius: 50%;
    font-size: 14px;
    font-weight: 700;
    color: #fff;
    background: linear-gradient(135deg, #5b6cff, #a855f7);
    box-shadow: 0 6px 14px -8px rgb(91 108 255 / 90%);
  }

  &__name {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__buttons {
    display: grid;
    grid-template-columns: repeat(
      auto-fit,
      minmax(96px, 1fr)
    ); // 英文按钮文字更长：放不下时自动换成一行一个

    gap: 6px;

    :deep(.van-button) {
      height: 40px; // 触控目标不小于 40px
      padding: 0 6px;
    }
  }

  &__popup {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    overflow: hidden;

    :deep(.van-popup__close-icon) {
      color: var(--u-text-3);
    }

    &--form {
      grid-template-rows: auto minmax(0, 1fr) auto;

      :deep(.van-popup__close-icon--top-left) {
        top: 15px;
        left: 14px;
        font-size: 18px;
      }
    }
  }

  &__title {
    margin: 0;
    padding: 16px 44px 10px;
    font-size: 16px;
    font-weight: 800;
    text-align: center;
  }

  &__form {
    min-height: 0;
    padding-bottom: 8px;
    overflow: auto;
    overscroll-behavior: contain;
  }

  &__hint {
    margin: 0;
    padding: 0 28px;
    font-size: 12px;
    line-height: 1.5;
    color: var(--u-text-3);
  }

  &__error {
    margin: 8px 0 0;
    padding: 0 28px;
    font-size: 13px;
    color: var(--u-danger);
  }

  &__foot {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: minmax(0, 1fr);
    gap: 10px;
    padding: 12px 16px calc(14px + env(safe-area-inset-bottom));

    :deep(.van-button) {
      height: 44px;
    }
  }
}
</style>
