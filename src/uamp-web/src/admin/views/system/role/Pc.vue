<!-- 角色权限（PC 与平板，Element Plus）：检索区 + 角色列表（不分页，整页滚动）+ 新增 / 编辑抽屉（下半部分是按模块分组的权限点网格）。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {Search} from '@element-plus/icons-vue'
import FormDrawer from '@/components/pc/FormDrawer/FormDrawer.vue'
// 权限点用手机端的"按模块分组网格"形态（骨架组件 PermissionTree 不能改，页面直接复用 mobile 的网格组件，
// 勾选值与原树完全一致：模块全选 + 按资源逐项勾选，父子联动）
import PermissionGrid from '@/components/mobile/PermissionTree/PermissionTree.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import type {Role} from '@/types'
import type {RolePageState} from './useRoleList'

defineOptions({inheritAttrs: false})
const props = defineProps<RolePageState>()
const {t} = useI18n()
const state = useViewProps(props)

// 模板里拿到的行是表格的宽松类型：在这里收窄成 Role
const asRole = (row: unknown) => row as Role

function typeProps(role: Role) {
  return role.is_builtin
    ? {label: t('system.role.typeBuiltin'), tone: 'info' as const}
    : {label: t('system.role.typeCustom'), tone: 'warn' as const}
}
</script>

<template>
  <div class="rl">
    <!-- 检索区：角色名称 / 编码关键字（原型图 55） -->
    <div class="rl__search">
      <el-input
        v-model="state.keyword"
        clearable
        :prefix-icon="Search"
        :placeholder="t('system.role.kwPlaceholder')"
        @keyup.enter="state.search()"
        @clear="state.reset()"
      />
      <el-button type="primary" @click="state.search()">{{ t('common.search') }}</el-button>
      <el-button @click="state.reset()">{{ t('common.reset') }}</el-button>
    </div>

    <div v-if="state.error" class="rl__error" role="alert">
      <el-alert type="error" show-icon :closable="false" :title="state.error" />
      <el-button type="primary" plain @click="state.load()">{{ t('common.retry') }}</el-button>
    </div>

    <el-skeleton v-if="state.loading && !state.hasData" :rows="8" animated />

    <template v-else>
      <div class="rl__card">
        <div class="rl__head">
          <b>{{ t('system.role.listTitle') }}</b>
          <el-button v-if="state.canCreate" type="primary" @click="state.openCreate()">
            {{ t('system.role.createBtn') }}
          </el-button>
        </div>
        <el-table :data="state.roles" row-key="id" :empty-text="t('system.role.empty')">
          <el-table-column :label="t('system.role.col.name')" min-width="200">
            <template #default="{row}">
              <el-tooltip :content="`${row.name}（${row.code}）`" placement="top" :show-after="200">
                <span class="rl__name">
                  <b class="u-ellipsis">{{ row.name }}</b>
                  <i class="u-mono u-ellipsis">{{ row.code }}</i>
                </span>
              </el-tooltip>
            </template>
          </el-table-column>
          <el-table-column :label="t('system.role.col.desc')" min-width="220" show-overflow-tooltip>
            <template #default="{row}">{{ asRole(row).description || '—' }}</template>
          </el-table-column>
          <el-table-column :label="t('system.role.col.permCount')" width="100">
            <template #default="{row}">
              <span class="u-mono">{{ asRole(row).permissions.length }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('system.role.col.adminCount')" width="100">
            <template #default="{row}">{{ asRole(row).admin_count }}</template>
          </el-table-column>
          <el-table-column :label="t('system.role.col.type')" width="100">
            <template #default="{row}">
              <StatusTag v-bind="typeProps(asRole(row))" />
            </template>
          </el-table-column>
          <el-table-column :label="t('common.actions')" width="140" fixed="right">
            <template #default="{row}">
              <el-button
                v-if="state.canUpdate && !state.isProtected(asRole(row))"
                link
                type="primary"
                @click="state.openEdit(asRole(row))"
              >
                {{ t('common.edit') }}
              </el-button>
              <el-button
                v-if="state.canDelete && !asRole(row).is_builtin"
                link
                type="danger"
                @click="state.remove(asRole(row))"
              >
                {{ t('common.delete') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </template>

    <!-- 新增 / 编辑：右侧抽屉，下半部分是按模块分组的权限点网格（勾模块即全选，父子联动） -->
    <FormDrawer
      v-model="state.formOpen"
      :title="state.editing ? t('system.role.editTitle') : t('system.role.createTitle')"
      :saving="state.saving"
      :dirty="state.formDirty"
      :width="560"
      @submit="state.submitForm()"
    >
      <el-form label-width="88px" @submit.prevent>
        <!-- 编码：新增时填写；编辑态只读（创建后不可修改，原型图 55） -->
        <el-form-item :label="t('system.role.form.code')" :error="state.formErrors.code">
          <!-- 编码统一转大写保存（提交时再做一次 toUpperCase） -->
          <el-input
            v-if="!state.editing"
            v-model="state.form.code"
            class="u-mono"
            :placeholder="t('system.role.form.codePlaceholder')"
          />
          <el-input v-else :model-value="state.form.code" class="u-mono" readonly />
        </el-form-item>
        <el-form-item :label="t('system.role.form.name')" :error="state.formErrors.name">
          <el-input v-model="state.form.name" />
        </el-form-item>
        <el-form-item :label="t('system.role.form.desc')">
          <el-input
            v-model="state.form.description"
            type="textarea"
            :rows="2"
            :placeholder="t('system.role.form.descPlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('system.role.form.sort')">
          <el-input-number v-model="state.form.sort" :step="10" controls-position="right" />
        </el-form-item>
      </el-form>

      <div class="rl__perm">
        <p class="rl__perm-head">{{ t('system.role.form.perms') }}</p>
        <p class="rl__perm-tip">{{ t('system.role.permTip') }}</p>
        <PermissionGrid v-model="state.form.permissions" :catalog="state.catalog" />
      </div>
    </FormDrawer>
  </div>
</template>

<style scoped lang="scss">
@use '../../../../styles/mixins' as *;

.rl {
  @include page;
}

.rl__search {
  display: grid;
  grid-template-columns: minmax(220px, 320px) max-content max-content;
  align-items: center;
  gap: 8px;
}

.rl__error {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;

  .el-alert {
    border-radius: 12px;
  }
}

.rl__card {
  @include card;

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
  padding: 12px 16px 14px;
}

.rl__head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;

  > b {
    font-size: 14px;
    font-weight: 700;
  }
}

.rl__name {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  min-width: 0;

  b {
    font-size: 13.5px;
    font-weight: 650;
    line-height: 1.3;
  }

  i {
    font-size: 11.5px;
    font-style: normal;
    line-height: 1.4;
    color: var(--u-text-3);
  }
}

.rl__perm {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  margin-top: 4px;
  padding-top: 12px;
  border-top: 1px solid #eef0f8;
}

.rl__perm-head {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
}

.rl__perm-tip {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--u-text-3);
}
</style>
