<!-- 角色权限（手机，Vant）：检索区 + 角色卡片（下拉刷新），新增 / 编辑从底部弹出（下半部分是权限点分组网格），删除收进"更多"，行内 编辑 / 复制。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import CardList from '@/components/mobile/CardList/CardList.vue'
import FormSheet from '@/components/mobile/FormSheet/FormSheet.vue'
import PermissionTreeMobile from '@/components/mobile/PermissionTree/PermissionTree.vue'
import {useViewProps} from '@/composables/useViewProps'
import type {Role} from '@/types'
import type {RolePageState} from './useRoleList'

defineOptions({inheritAttrs: false})
const props = defineProps<RolePageState>()
const {t} = useI18n()
const state = useViewProps(props)

function typeProps(role: Role) {
  return role.is_builtin
    ? {label: t('system.role.typeBuiltin'), tone: 'info' as const}
    : {label: t('system.role.typeCustom'), tone: 'warn' as const}
}

// "更多"操作面板：编辑 / 复制在行内，删除收进面板
const sheetRow = ref<Role | null>(null)
const sheetOpen = ref(false)
const sheetActions = computed(() => {
  const row = sheetRow.value
  if (!row || !state.canDelete || row.is_builtin) return []
  return [{name: t('common.delete'), key: 'delete', danger: true}]
})

function runSheet(action: {key: string}) {
  const row = sheetRow.value
  sheetOpen.value = false
  if (row && action.key === 'delete') void state.remove(row)
}
</script>

<template>
  <div class="rlm">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="true"
      :empty="state.roles.length === 0 && !state.error"
      :empty-text="t('system.role.empty')"
      :error="state.error"
      @refresh="state.refresh()"
    >
      <template #search>
        <div class="rlm__search">
          <!-- 检索区：角色名称 / 编码关键字（清空即重置） -->
          <van-search
            v-model="state.keyword"
            shape="round"
            :placeholder="t('system.role.kwPlaceholder')"
            @search="state.search()"
            @clear="state.reset()"
          />
          <span class="rlm__hint">{{ t('system.role.permTip') }}</span>
        </div>
      </template>

      <div v-if="state.error" class="rlm__error" role="alert">
        <van-icon name="warning-o" aria-hidden="true" />
        <span class="rlm__error-text">{{ state.error }}</span>
        <van-button size="small" type="primary" plain @click="state.load()">
          {{ t('common.retry') }}
        </van-button>
      </div>

      <van-skeleton v-if="state.loading && !state.hasData" :row="6" class="rlm__card" />

      <!-- 角色卡片 -->
      <div v-for="role in state.roles" :key="role.id" class="rlm__item">
        <div class="rlm__top">
          <span class="rlm__title">
            <b>{{ role.name }}</b>
            <i class="u-mono">{{ role.code }}</i>
          </span>
          <StatusTag v-bind="typeProps(role)" />
        </div>
        <div class="rlm__fields">
          <span v-if="role.description" class="rlm__wide">
            <i>{{ t('system.role.col.desc') }}</i>
            <b>{{ role.description }}</b>
          </span>
          <span>
            <i>{{ t('system.role.col.permCount') }}</i>
            <b class="u-mono">{{ role.permissions.length }}</b>
          </span>
          <span>
            <i>{{ t('system.role.col.adminCount') }}</i>
            <b class="u-mono">{{ role.admin_count }}</b>
          </span>
        </div>
        <div class="rlm__acts">
          <van-button
            v-if="state.canUpdate && !state.isProtected(role)"
            size="small"
            plain
            type="primary"
            @click="state.openEdit(role)"
          >
            {{ t('common.edit') }}
          </van-button>
          <!-- 复制：预填新建表单（原型图 56） -->
          <van-button
            v-if="state.canCreate"
            size="small"
            plain
            type="primary"
            @click="state.copyRole(role)"
          >
            {{ t('system.role.copy') }}
          </van-button>
          <van-button
            v-if="state.canDelete && !role.is_builtin"
            size="small"
            plain
            type="primary"
            icon="ellipsis"
            class="rlm__more"
            :aria-label="t('common.more')"
            @click="
              () => {
                sheetRow = role
                sheetOpen = true
              }
            "
          />
        </div>
      </div>
      <div class="rlm__list-bottom"></div>
    </CardList>

    <!-- 新增：悬浮的加号按钮 -->
    <button
      v-if="state.canCreate"
      type="button"
      class="rlm__fab"
      :aria-label="t('system.role.createBtn')"
      @click="state.openCreate()"
    >
      <van-icon name="plus" />
    </button>

    <!-- 新增 / 编辑：底部表单弹层，下半部分是权限点树 -->
    <FormSheet
      v-model="state.formOpen"
      :title="state.editing ? t('system.role.editTitle') : t('system.role.createTitle')"
      :saving="state.saving"
      :dirty="state.formDirty"
      @submit="state.submitForm()"
    >
      <van-form @submit.prevent>
        <van-cell-group inset>
          <!-- 编码：新增时填写；编辑态只读（创建后不可修改），与 PC 一致 -->
          <van-field
            v-if="!state.editing"
            v-model="state.form.code"
            clearable
            class="u-mono"
            :label="t('system.role.form.code')"
            :placeholder="t('system.role.form.codePlaceholder')"
            :error-message="state.formErrors.code"
          />
          <van-field
            v-else
            :model-value="state.form.code"
            readonly
            class="u-mono"
            :label="t('system.role.form.code')"
          />
          <van-field
            v-model="state.form.name"
            clearable
            :label="t('system.role.form.name')"
            :error-message="state.formErrors.name"
          />
          <van-field
            v-model="state.form.description"
            type="textarea"
            rows="2"
            autosize
            :label="t('system.role.form.desc')"
            :placeholder="t('system.role.form.descPlaceholder')"
          />
          <van-field :label="t('system.role.form.sort')">
            <template #input>
              <van-stepper
                :model-value="state.form.sort"
                :step="10"
                @update:model-value="state.form.sort = Number($event)"
              />
            </template>
          </van-field>
        </van-cell-group>
        <p class="rlm__perm-head">{{ t('system.role.form.perms') }}</p>
        <p class="rlm__perm-tip">{{ t('system.role.permTip') }}</p>
        <PermissionTreeMobile v-model="state.form.permissions" :catalog="state.catalog" />
      </van-form>
    </FormSheet>

    <!-- "更多"操作面板（删除） -->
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
.rlm {
  position: relative;
  min-width: 0;
  height: 100%;

  // 角色列表不分页，不存在"没有更多了"
  :deep(.van-list__finished-text) {
    display: none;
  }

  &__search {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 4px;
    padding: 4px 16px 8px;
  }

  &__hint {
    font-size: 12px;
    line-height: 1.5;
    color: var(--u-text-3);
  }

  &__error {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    margin: 10px 16px 0;
    padding: 9px 12px;
    border-radius: 12px;
    font-size: 13px;
    color: #be123c;
    background: #ffe9ec;
  }

  &__error-text {
    min-width: 0;
  }

  &__card {
    margin: 10px 16px 0;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 90%);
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
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
  }

  &__title {
    display: grid;
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 15px;
      font-weight: 700;
      white-space: nowrap;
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
    padding: 10px 0;
    border-top: 1px dashed #e8ebf5;

    :deep(.van-button) {
      height: 40px;
    }
  }

  &__more {
    :deep(.van-icon) {
      font-size: 16px;
    }
  }

  &__list-bottom {
    height: 8px;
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

  &__perm-head {
    margin: 12px 16px 0;
    font-size: 14px;
    font-weight: 700;
  }

  &__perm-tip {
    margin: 4px 16px 0;
    font-size: 12px;
    line-height: 1.6;
    color: var(--u-text-3);
  }
}
</style>
