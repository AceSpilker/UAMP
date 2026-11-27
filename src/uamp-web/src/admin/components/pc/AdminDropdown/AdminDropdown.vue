<!-- 后台顶栏右侧的"当前管理员"菜单（el-dropdown）：头像、名称；下拉里是个人信息、修改密码、退出登录。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {ArrowDown, Lock, SwitchButton, User} from '@element-plus/icons-vue'
import {useAccountActions} from '@/admin/composables/useAccountActions'

const {t} = useI18n()
// 只建一份：菜单、个人信息与修改密码共用同一组状态
const {user, profileOpen, password, logout} = useAccountActions()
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
  <el-dropdown trigger="click" placement="bottom-end">
    <button type="button" class="admin-dropdown" :aria-label="t('common.adminMenu')">
      <span class="admin-dropdown__avatar" aria-hidden="true">{{ user.initial }}</span>
      <span class="admin-dropdown__name">{{ user.displayName }}</span>
      <el-icon class="admin-dropdown__caret" aria-hidden="true"><ArrowDown /></el-icon>
    </button>
    <template #dropdown>
      <el-dropdown-menu>
        <el-dropdown-item @click="profileOpen = true">
          <el-icon><User /></el-icon>
          <span class="admin-dropdown__label">{{ t('common.profile') }}</span>
        </el-dropdown-item>
        <el-dropdown-item @click="showPassword()">
          <el-icon><Lock /></el-icon>
          <span class="admin-dropdown__label">{{ t('common.changePassword') }}</span>
        </el-dropdown-item>
        <el-dropdown-item divided @click="logout()">
          <el-icon><SwitchButton /></el-icon>
          <span class="admin-dropdown__label admin-dropdown__label--danger">{{
            t('common.logout')
          }}</span>
        </el-dropdown-item>
      </el-dropdown-menu>
    </template>
  </el-dropdown>

  <!-- 个人信息 -->
  <el-dialog v-model="profileOpen" :title="t('common.profile')" width="420px" align-center>
    <div class="admin-dropdown__profile">
      <span class="admin-dropdown__avatar admin-dropdown__avatar--large" aria-hidden="true">{{
        user.initial
      }}</span>
      <el-descriptions :column="1" border>
        <el-descriptions-item :label="t('common.username')">{{
          user.username
        }}</el-descriptions-item>
        <el-descriptions-item :label="t('common.displayName')">{{
          user.displayName
        }}</el-descriptions-item>
        <el-descriptions-item :label="t('common.superAdmin')">
          {{ user.isSuperuser ? t('common.yes') : t('common.no') }}
        </el-descriptions-item>
        <el-descriptions-item :label="t('common.permissionCount', {n: user.permissions.size})">
          {{ user.permissions.size }}
        </el-descriptions-item>
      </el-descriptions>
    </div>
    <template #footer>
      <el-button type="primary" @click="profileOpen = false">{{ t('common.close') }}</el-button>
    </template>
  </el-dialog>

  <!-- 修改密码 -->
  <el-dialog
    :model-value="passwordOpen"
    :title="t('common.changePassword')"
    width="440px"
    align-center
    :close-on-click-modal="false"
    @update:model-value="!$event && closePassword()"
  >
    <el-form class="admin-dropdown__form" label-position="top" @submit.prevent="submitPassword()">
      <el-form-item :label="t('login.password.old')" :error="errors.old_password">
        <el-input
          v-model="form.old_password"
          type="password"
          show-password
          autocomplete="current-password"
          :placeholder="t('login.password.oldPlaceholder')"
        />
      </el-form-item>
      <el-form-item :label="t('login.password.new')" :error="errors.new_password">
        <el-input
          v-model="form.new_password"
          type="password"
          show-password
          autocomplete="new-password"
          :placeholder="t('login.password.newPlaceholder')"
        />
        <p class="admin-dropdown__hint">{{ t('login.password.rule') }}</p>
      </el-form-item>
      <el-form-item :label="t('login.password.confirm')" :error="errors.confirm_password">
        <el-input
          v-model="form.confirm_password"
          type="password"
          show-password
          autocomplete="new-password"
          :placeholder="t('login.password.confirmPlaceholder')"
        />
      </el-form-item>
      <p v-if="error" class="admin-dropdown__error" role="alert">{{ error }}</p>
    </el-form>
    <template #footer>
      <el-button :disabled="passwordSaving" @click="closePassword()">{{
        t('common.cancel')
      }}</el-button>
      <el-button
        type="primary"
        :loading="passwordSaving"
        :disabled="!canSubmit"
        @click="submitPassword()"
      >
        {{ t('common.save') }}
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped lang="scss">
.admin-dropdown {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 8px;
  padding: 4px 10px 4px 5px;
  border: 1px solid #e6e8f6;
  border-radius: 99px;
  font: inherit;
  background: #f5f6fd;
  cursor: pointer;

  &:focus-visible {
    outline: 2px solid var(--u-primary);
    outline-offset: 2px;
  }
}

.admin-dropdown__avatar {
  display: inline-grid;
  place-content: center;
  width: 28px;
  height: 28px;
  border-radius: 50%;
  font-size: 13px;
  font-weight: 800;
  color: #fff;
  background: linear-gradient(135deg, #22d3ee, #5b6cff 55%, #a855f7);

  &--large {
    width: 56px;
    height: 56px;
    margin-bottom: 12px;
    font-size: 24px;
  }
}

.admin-dropdown__name {
  max-width: 120px;
  overflow: hidden;
  font-size: 13px;
  font-weight: 650;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.admin-dropdown__caret {
  font-size: 12px;
  color: var(--u-text-3);
}

.admin-dropdown__label {
  margin-left: 8px;

  &--danger {
    color: var(--u-danger);
  }
}

.admin-dropdown__profile {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: center;
}

.admin-dropdown__form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
}

.admin-dropdown__hint {
  margin: 6px 0 0;
  font-size: 12px;
  line-height: 1.5;
  color: var(--u-text-3);
}

.admin-dropdown__error {
  margin: 0;
  font-size: 13px;
  color: var(--u-danger);
}
</style>
