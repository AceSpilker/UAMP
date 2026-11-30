<!-- 管理员管理（PC 与平板，Element Plus）：ListPage 骨架 + 新增 / 编辑抽屉 + 重置密码小弹窗。管理员不提供删除；不能停用自己。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {More} from '@element-plus/icons-vue'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import FormDrawer from '@/components/pc/FormDrawer/FormDrawer.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import type {Admin} from '@/types'
import type {AdminPageState} from './useAdminList'

defineOptions({inheritAttrs: false})
const props = defineProps<AdminPageState>()
const {t} = useI18n()
const state = useViewProps(props)

// 模板里拿到的行是表格的宽松类型：在这里收窄成 Admin
const asAdmin = (row: unknown) => row as Admin

const rowName = (row: {display_name: string; username: string}) => row.display_name || row.username
/** 头像字母：显示名（没有就用户名）的首字 */
const initial = (row: {display_name: string; username: string}) =>
  Array.from((row.display_name || row.username).trim())[0] ?? '?'
</script>

<template>
  <ListPage
    :rows="state.rows"
    :total="state.total"
    :loading="state.loading"
    :page="state.page"
    :page-size="state.pageSize"
    :error="state.error"
    :action-width="200"
    @update:page="state.page = $event"
    @update:page-size="state.pageSize = $event"
    @search="state.search()"
    @retry="state.load()"
  >
    <template #search>
      <el-form-item class="span-2">
        <el-input
          v-model="state.query.keyword"
          clearable
          :placeholder="t('system.admin.kwPlaceholder')"
          @keyup.enter="state.search()"
          @clear="state.search()"
        />
      </el-form-item>
      <el-form-item>
        <el-select v-model="state.query.is_active" :placeholder="t('system.admin.statusAll')">
          <el-option
            v-for="item in state.statusOptions"
            :key="item.value"
            :label="item.label"
            :value="item.value"
          />
        </el-select>
      </el-form-item>
      <el-form-item>
        <el-button type="primary" @click="state.search()">{{ t('common.search') }}</el-button>
        <el-button @click="state.reset()">{{ t('common.reset') }}</el-button>
      </el-form-item>
    </template>

    <template #toolbar>
      <div class="adm__title">
        <b>{{ t('system.admin.listTitle') }}</b>
      </div>
      <el-button v-if="state.canCreate" type="primary" @click="state.openCreate()">
        {{ t('system.admin.createBtn') }}
      </el-button>
    </template>

    <!-- 管理员：头像 + 用户名 + 显示名 合并列（原型图 52） -->
    <el-table-column :label="t('system.admin.col.admin')" min-width="220">
      <template #default="{row}">
        <el-tooltip
          :content="`${row.username}（${row.display_name || '—'}）`"
          placement="top"
          :show-after="200"
        >
          <span class="adm__user">
            <span class="adm__avatar" aria-hidden="true">{{ initial(asAdmin(row)) }}</span>
            <span class="adm__user-text">
              <b>
                <span class="u-mono">{{ row.username }}</span>
                <span v-if="row.is_superuser" class="adm__super">{{ t('common.superAdmin') }}</span>
              </b>
              <i>{{ row.display_name || '—' }}</i>
            </span>
          </span>
        </el-tooltip>
      </template>
    </el-table-column>
    <el-table-column :label="t('system.admin.col.roles')" min-width="180">
      <template #default="{row}">
        <span v-if="row.roles.length === 0" class="adm__muted">{{ t('system.admin.noRole') }}</span>
        <el-tooltip
          v-else
          :content="row.roles.map((r: {name: string}) => r.name).join('、')"
          placement="top"
          :show-after="200"
        >
          <span class="adm__roles">
            <el-tag v-for="role in row.roles" :key="role.id" size="small" effect="light" round>
              {{ role.name }}
            </el-tag>
          </span>
        </el-tooltip>
      </template>
    </el-table-column>
    <el-table-column :label="t('system.admin.col.lastLogin')" width="165" show-overflow-tooltip>
      <template #default="{row}">
        <span class="u-mono">{{
          formatDateTime(row.last_login_at) || t('common.time.never')
        }}</span>
      </template>
    </el-table-column>
    <el-table-column :label="t('system.admin.col.lastIp')" width="130" show-overflow-tooltip>
      <template #default="{row}">
        <span class="u-mono">{{ row.last_login_ip || '—' }}</span>
      </template>
    </el-table-column>
    <el-table-column :label="t('system.admin.col.status')" width="90">
      <template #default="{row}">
        <el-switch
          :model-value="row.is_active"
          :disabled="row.is_self || !state.canEnable"
          :loading="state.togglingId === row.id"
          :aria-label="t('system.admin.col.status')"
          @change="state.toggleActive(asAdmin(row))"
        />
      </template>
    </el-table-column>

    <!-- 行内操作：编辑 / 重置密码 / ···（启停收进 ···；与手机端一致，原型图 52/53） -->
    <template #actions="{row}">
      <el-button v-if="state.canUpdate" link type="primary" @click="state.openEdit(asAdmin(row))">
        {{ t('common.edit') }}
      </el-button>
      <el-button v-if="state.canReset" link type="primary" @click="state.openReset(asAdmin(row))">
        {{ t('system.admin.reset') }}
      </el-button>
      <el-dropdown v-if="state.canEnable" trigger="click">
        <el-button link type="primary" class="adm__more" :aria-label="t('common.more')">
          <el-icon><More /></el-icon>
        </el-button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item
              :disabled="asAdmin(row).is_self"
              @click="state.toggleActive(asAdmin(row))"
            >
              {{ asAdmin(row).is_active ? t('common.disable') : t('common.enable') }}
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </template>
  </ListPage>

  <!-- 新增 / 编辑：右侧抽屉。用户名与初始密码只在新增时出现（创建后不可修改） -->
  <FormDrawer
    v-model="state.formOpen"
    :title="state.editing ? t('system.admin.editTitle') : t('system.admin.createTitle')"
    :saving="state.saving"
    :dirty="state.formDirty"
    @submit="state.submitForm()"
  >
    <el-form label-width="108px" @submit.prevent>
      <el-form-item
        v-if="!state.editing"
        :label="t('system.admin.form.username')"
        :error="state.formErrors.username"
      >
        <el-input
          v-model="state.form.username"
          :placeholder="t('system.admin.form.usernamePlaceholder')"
        />
      </el-form-item>
      <el-form-item
        v-if="!state.editing"
        :label="t('system.admin.form.password')"
        :error="state.formErrors.password"
      >
        <el-input
          v-model="state.form.password"
          type="password"
          show-password
          autocomplete="new-password"
          :placeholder="t('system.admin.form.passwordPlaceholder')"
        />
        <span class="adm__tip">{{ t('login.password.rule') }}</span>
      </el-form-item>
      <el-form-item
        :label="t('system.admin.form.displayName')"
        :error="state.formErrors.display_name"
      >
        <el-input
          v-model="state.form.display_name"
          :placeholder="t('system.admin.form.displayNamePlaceholder')"
        />
      </el-form-item>
      <el-form-item :label="t('system.admin.form.roles')" :error="state.formErrors.role_ids">
        <el-select
          v-model="state.form.role_ids"
          multiple
          collapse-tags
          :placeholder="t('system.admin.form.rolesPlaceholder')"
        >
          <el-option
            v-for="role in state.roles"
            :key="role.id"
            :label="role.name"
            :value="role.id"
          />
        </el-select>
      </el-form-item>
      <el-form-item :label="t('system.admin.form.email')" :error="state.formErrors.email">
        <el-input
          v-model="state.form.email"
          :placeholder="t('system.admin.form.emailPlaceholder')"
        />
      </el-form-item>
      <el-form-item :label="t('system.admin.form.phone')" :error="state.formErrors.phone">
        <el-input
          v-model="state.form.phone"
          :placeholder="t('system.admin.form.phonePlaceholder')"
        />
      </el-form-item>
    </el-form>
  </FormDrawer>

  <!-- 重置密码：危险确认通过后，在这里输入新密码 -->
  <el-dialog
    v-model="state.resetOpen"
    :title="t('system.admin.resetTitle')"
    width="420px"
    :before-close="state.mayCloseReset"
    @closed="state.resetTarget = null"
  >
    <p v-if="state.resetTarget" class="adm__reset-for">
      {{ t('system.admin.resetFor', {name: rowName(state.resetTarget)}) }}
    </p>
    <el-form label-width="88px" @submit.prevent>
      <el-form-item :label="t('system.admin.resetNew')" :error="state.resetErrors.new_password">
        <el-input
          v-model="state.resetPassword"
          type="password"
          show-password
          autocomplete="new-password"
          :placeholder="t('system.admin.form.passwordPlaceholder')"
        />
        <span class="adm__tip">{{ t('login.password.rule') }}</span>
      </el-form-item>
    </el-form>
    <template #footer>
      <el-button :disabled="state.resetSaving" @click="state.resetOpen = false">
        {{ t('common.cancel') }}
      </el-button>
      <el-button type="primary" :loading="state.resetSaving" @click="state.submitReset()">
        {{ t('common.confirm') }}
      </el-button>
    </template>
  </el-dialog>
</template>

<style scoped lang="scss">
.adm__title {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-items: center;
}

// 管理员合并列：头像 + 用户名（含超管标记）+ 显示名
.adm__user {
  display: inline-grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 10px;
  min-width: 0;
}

.adm__avatar {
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

.adm__user-text {
  display: grid;
  min-width: 0;

  b {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    justify-content: start;
    gap: 6px;
    min-width: 0;
    font-size: 13.5px;
    font-weight: 650;
    line-height: 1.3;

    .u-mono {
      overflow: hidden;
      white-space: nowrap;
      text-overflow: ellipsis;
    }
  }

  i {
    overflow: hidden;
    font-size: 12px;
    font-style: normal;
    line-height: 1.4;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.adm__super {
  padding: 0 8px;
  border: 1px solid #c3caff;
  border-radius: 99px;
  font-size: 11.5px;
  font-weight: 600;
  line-height: 20px;
  color: #4338ca;
  background: #eef0ff;
}

// 角色标签一行排列：超出部分裁剪（完整列表在悬停 tooltip 里）
.adm__roles {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 4px;
  min-width: 0;
  max-width: 100%;
  overflow: hidden;
}

.adm__muted {
  font-size: 12.5px;
  color: var(--u-text-3);
}

.adm__more {
  .el-icon {
    font-size: 16px;
  }
}

.adm__tip {
  display: block;
  width: 100%;
  margin-top: 4px;
  font-size: 12px;
  line-height: 1.5;
  color: var(--u-text-3);
}

.adm__reset-for {
  margin: 0 0 12px;
  font-size: 13px;
  color: var(--u-text-2);
}
</style>
