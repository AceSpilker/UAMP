<!-- 管理员管理（手机，Vant）：检索区固定，管理员卡片（下拉刷新、上拉加载），新增 / 编辑 / 重置密码从底部弹出；行内操作 编辑 / 重置密码 / ···，启停收进 ···。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import CardList from '@/components/mobile/CardList/CardList.vue'
import FormSheet from '@/components/mobile/FormSheet/FormSheet.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {activeProps} from '@/utils/dict'
import type {Admin} from '@/types'
import type {AdminPageState} from './useAdminList'

defineOptions({inheritAttrs: false})
const props = defineProps<AdminPageState>()
const {t} = useI18n()
const state = useViewProps(props)

// van-dropdown-item 的选项是 {text, value} 形状
const statusDropdown = computed(() =>
  state.statusOptions.map((item) => ({text: item.label, value: item.value})),
)

// "···"操作面板（行内是 编辑 / 重置密码 / ···，启停收进面板；与 PC 一致，原型图 53）
const sheetRow = ref<Admin | null>(null)
const sheetOpen = ref(false)
const sheetActions = computed(() => {
  const row = sheetRow.value
  if (!row || !state.canEnable) return []
  const actions: {name: string; key: string; danger?: boolean; disabled?: boolean}[] = [
    {
      name: row.is_active ? t('common.disable') : t('common.enable'),
      key: 'toggle',
      danger: row.is_active,
      disabled: row.is_self,
    },
  ]
  return actions
})

function runSheet(action: {key: string}) {
  const row = sheetRow.value
  sheetOpen.value = false
  if (!row) return
  if (action.key === 'toggle') void state.toggleActive(row)
}

// 角色多选：底部弹出的复选列表
const rolesOpen = ref(false)

function openRoles() {
  rolesOpen.value = true
}

function toggleRole(id: number) {
  const next = state.form.role_ids.includes(id)
    ? state.form.role_ids.filter((item) => item !== id)
    : [...state.form.role_ids, id]
  state.form.role_ids = next
}

const roleNames = computed(() => {
  const hit = new Map(state.roles.map((role) => [role.id, role.name]))
  return state.form.role_ids.map((id) => hit.get(id) ?? String(id))
})

const rowName = (row: Admin) => row.display_name || row.username
const initial = (row: Admin) => Array.from((row.display_name || row.username).trim())[0] ?? '?'
</script>

<template>
  <div class="admm">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="state.finished"
      :empty="state.rows.length === 0 && !state.error"
      :empty-text="t('system.admin.empty')"
      :error="state.error"
      @refresh="state.refresh()"
      @load="state.loadMore()"
    >
      <template #search>
        <div class="admm__search">
          <van-search
            v-model="state.query.keyword"
            shape="round"
            :placeholder="t('system.admin.kwPlaceholder')"
            @search="state.search()"
            @clear="state.search()"
          />
          <van-dropdown-menu>
            <van-dropdown-item v-model="state.query.is_active" :options="statusDropdown" />
          </van-dropdown-menu>
        </div>
      </template>

      <!-- 管理员卡片 -->
      <div v-for="row in state.rows" :key="row.id" class="admm__item">
        <div class="admm__top">
          <span class="admm__avatar" aria-hidden="true">{{ initial(row) }}</span>
          <span class="admm__title">
            <b>
              {{ row.username }}
              <span v-if="row.is_superuser" class="admm__super">{{ t('common.superAdmin') }}</span>
            </b>
            <i>{{ row.display_name || '—' }}</i>
          </span>
          <StatusTag v-bind="activeProps(row.is_active)" />
        </div>
        <div class="admm__fields">
          <span class="admm__wide">
            <i>{{ t('system.admin.col.roles') }}</i>
            <b>{{
              row.roles.length
                ? row.roles.map((role) => role.name).join('、')
                : t('system.admin.noRole')
            }}</b>
          </span>
          <span class="admm__wide">
            <i>{{ t('system.admin.col.lastLogin') }}</i>
            <b class="u-mono">{{ formatDateTime(row.last_login_at) || t('common.time.never') }}</b>
          </span>
          <span>
            <i>{{ t('system.admin.col.lastIp') }}</i>
            <b class="u-mono">{{ row.last_login_ip || '—' }}</b>
          </span>
        </div>
        <div class="admm__acts">
          <van-button
            v-if="state.canUpdate"
            size="small"
            plain
            type="primary"
            @click="state.openEdit(row)"
          >
            {{ t('common.edit') }}
          </van-button>
          <van-button
            v-if="state.canReset"
            size="small"
            plain
            type="primary"
            @click="state.openReset(row)"
          >
            {{ t('system.admin.reset') }}
          </van-button>
          <van-button
            v-if="state.canEnable"
            size="small"
            plain
            type="primary"
            icon="ellipsis"
            class="admm__more"
            :aria-label="t('common.more')"
            @click="
              () => {
                sheetRow = row
                sheetOpen = true
              }
            "
          />
        </div>
      </div>
    </CardList>

    <!-- 新增：悬浮的加号按钮 -->
    <button
      v-if="state.canCreate"
      type="button"
      class="admm__fab"
      :aria-label="t('system.admin.createBtn')"
      @click="state.openCreate()"
    >
      <van-icon name="plus" />
    </button>

    <!-- 新增 / 编辑：底部表单弹层 -->
    <FormSheet
      v-model="state.formOpen"
      :title="state.editing ? t('system.admin.editTitle') : t('system.admin.createTitle')"
      :saving="state.saving"
      :dirty="state.formDirty"
      @submit="state.submitForm()"
    >
      <van-form @submit.prevent>
        <van-cell-group inset>
          <template v-if="!state.editing">
            <van-field
              v-model="state.form.username"
              clearable
              :label="t('system.admin.form.username')"
              :placeholder="t('system.admin.form.usernamePlaceholder')"
              :error-message="state.formErrors.username"
            />
            <van-field
              v-model="state.form.password"
              type="password"
              :label="t('system.admin.form.password')"
              :placeholder="t('system.admin.form.passwordPlaceholder')"
              :error-message="state.formErrors.password"
            />
            <div class="admm__tip">{{ t('login.password.rule') }}</div>
          </template>
          <van-field
            v-model="state.form.display_name"
            clearable
            :label="t('system.admin.form.displayName')"
            :placeholder="t('system.admin.form.displayNamePlaceholder')"
            :error-message="state.formErrors.display_name"
          />
          <!-- 角色多选：点开底部的复选列表 -->
          <van-field
            readonly
            is-link
            :model-value="roleNames.join('、')"
            :label="t('system.admin.form.roles')"
            :placeholder="t('system.admin.form.rolesPlaceholder')"
            :error-message="state.formErrors.role_ids"
            @click="openRoles()"
          />
          <van-field
            v-model="state.form.email"
            clearable
            :label="t('system.admin.form.email')"
            :placeholder="t('system.admin.form.emailPlaceholder')"
            :error-message="state.formErrors.email"
          />
          <van-field
            v-model="state.form.phone"
            clearable
            :label="t('system.admin.form.phone')"
            :placeholder="t('system.admin.form.phonePlaceholder')"
            :error-message="state.formErrors.phone"
          />
        </van-cell-group>
      </van-form>
    </FormSheet>

    <!-- 角色复选列表 -->
    <van-popup
      :show="rolesOpen"
      position="bottom"
      round
      class="admm__roles-pop"
      :style="{maxHeight: '70%'}"
      @update:show="rolesOpen = $event"
    >
      <div class="admm__roles-head">{{ t('system.admin.form.roles') }}</div>
      <div class="admm__roles-body">
        <van-cell-group>
          <van-cell
            v-for="role in state.roles"
            :key="role.id"
            :title="role.name"
            clickable
            @click="toggleRole(role.id)"
          >
            <template #right-icon>
              <van-checkbox :model-value="state.form.role_ids.includes(role.id)" shape="square" />
            </template>
          </van-cell>
        </van-cell-group>
        <p v-if="state.roles.length === 0" class="admm__roles-empty">
          {{ t('system.admin.noRole') }}
        </p>
      </div>
      <div class="admm__roles-foot">
        <van-button block type="primary" @click="rolesOpen = false">{{
          t('common.confirm')
        }}</van-button>
      </div>
    </van-popup>

    <!-- 重置密码：底部表单弹层（入口已先做过危险确认） -->
    <FormSheet
      v-model="state.resetOpen"
      :title="t('system.admin.resetTitle')"
      :saving="state.resetSaving"
      :submit-text="t('common.confirm')"
    >
      <p v-if="state.resetTarget" class="admm__reset-for">
        {{ t('system.admin.resetFor', {name: rowName(state.resetTarget)}) }}
      </p>
      <van-cell-group inset>
        <van-field
          v-model="state.resetPassword"
          type="password"
          :label="t('system.admin.resetNew')"
          :placeholder="t('system.admin.form.passwordPlaceholder')"
          :error-message="state.resetErrors.new_password"
        />
      </van-cell-group>
      <div class="admm__tip">{{ t('login.password.rule') }}</div>
    </FormSheet>

    <!-- "更多"操作面板 -->
    <van-action-sheet
      :show="sheetOpen"
      :actions="sheetActions"
      :cancel-text="t('common.cancel')"
      close-on-popstate
      @select="runSheet($event)"
      @cancel="sheetOpen = false"
      @update:show="sheetOpen = $event"
    />
  </div>
</template>

<style scoped lang="scss">
.admm {
  position: relative; // 新增按钮（绝对定位）的参照
  min-width: 0;
  height: 100%;

  &__search {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
  }

  &__item {
    margin: 8px 16px 0;
    padding: 12px 12px 0;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 93%);
    box-shadow:
      0 1px 2px rgb(16 24 40 / 4%),
      0 14px 30px -26px rgb(76 81 191 / 50%);
  }

  &__top {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
  }

  &__avatar {
    display: inline-grid;
    place-content: center;
    width: 34px;
    height: 34px;
    border-radius: 50%;
    font-size: 14px;
    font-weight: 800;
    color: #fff;
    background: linear-gradient(135deg, #22d3ee, #5b6cff 55%, #a855f7);
  }

  &__title {
    display: grid;
    min-width: 0;

    b {
      display: grid;
      grid-template-columns: auto minmax(0, 1fr);
      align-items: center;
      gap: 6px;
      min-width: 0;
      font-size: 14.5px;
      font-weight: 700;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }

    i {
      overflow: hidden;
      font-size: 12px;
      font-style: normal;
      color: var(--u-text-3);
      white-space: nowrap;
      text-overflow: ellipsis;
    }
  }

  &__super {
    padding: 0 8px;
    border: 1px solid #c3caff;
    border-radius: 99px;
    font-size: 11px;
    font-weight: 600;
    line-height: 18px;
    color: #4338ca;
    background: #eef0ff;
  }

  &__fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 12px;
    margin: 8px 0 10px;

    span {
      display: grid;
      grid-template-columns: max-content minmax(0, 1fr);
      gap: 6px;
      min-width: 0;
      font-size: 12.5px;
    }

    i {
      font-style: normal;
      color: var(--u-text-3);
      white-space: nowrap;
    }

    b {
      min-width: 0;
      font-weight: 600;
      color: var(--u-text-2);
      overflow-wrap: anywhere;
    }
  }

  &__wide {
    grid-column: 1 / -1;
  }

  &__acts {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: minmax(0, 1fr);
    gap: 8px;
    margin-top: 2px;
    padding: 10px 0;
    border-top: 1px dashed #e8ebf5;

    :deep(.van-button) {
      height: 40px; // 触控目标不小于 40px
    }
  }

  &__more {
    :deep(.van-icon) {
      font-size: 16px;
    }
  }

  &__fab {
    position: absolute;
    right: 16px;
    bottom: 64px;
    z-index: 5;
    display: inline-grid;
    place-content: center;
    width: 48px;
    height: 48px;
    padding: 0;
    border: 0;
    border-radius: 50%;
    font-size: 22px;
    color: #fff;
    background: var(--u-gradient);
    box-shadow: 0 12px 24px -10px rgb(91 108 255 / 80%);
    cursor: pointer;
  }

  &__tip {
    padding: 4px 32px 0;
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__roles-pop {
    display: grid;
    grid-template-rows: auto minmax(0, 1fr) auto;
    overflow: hidden;
  }

  &__roles-head {
    padding: 16px 16px 8px;
    font-size: 16px;
    font-weight: 800;
    text-align: center;
  }

  &__roles-body {
    min-height: 0;
    overflow: auto;
    overscroll-behavior: contain;
    padding-bottom: 8px;
  }

  &__roles-empty {
    margin: 0;
    padding: 16px;
    font-size: 13px;
    color: var(--u-text-3);
    text-align: center;
  }

  &__roles-foot {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    padding: 12px 16px calc(14px + env(safe-area-inset-bottom));
    border-top: 1px solid #eef0f8;

    :deep(.van-button) {
      height: 44px;
    }
  }

  &__reset-for {
    margin: 0 0 10px;
    font-size: 13px;
    color: var(--u-text-2);
  }
}
</style>
