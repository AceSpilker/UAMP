<!-- 应用分组（PC 与平板，Element Plus）：不分页的分组列表（上移 / 下移排序、状态开关、内置标记），
     新增 / 编辑字段少，用居中对话框。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {Plus} from '@element-plus/icons-vue'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {activeProps} from '@/utils/dict'
import type {AppGroupPageState, GroupRow} from './useAppGroup'
import type {AppGroup} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AppGroupPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** 状态筛选下拉 */
const statusOptions = computed(() => [
  {label: t('app.group.statusAll'), value: ''},
  {label: activeProps(true).label, value: 'true'},
  {label: activeProps(false).label, value: 'false'},
])

/** 创建人：显示名（系统创建或查不到时为 —） */
function createdBy(row: AppGroup): string {
  const value = (row as GroupRow).created_by_name
  return value ?? '—'
}
</script>

<template>
  <div class="agroup">
    <ListPage
      :rows="state.shownRows"
      :total="state.shownRows.length"
      :loading="state.loading"
      :page="1"
      :page-size="Math.max(1, state.shownRows.length)"
      :action-width="130"
      :error="state.error"
      @search="state.reload()"
      @retry="state.reload()"
    >
      <template #search>
        <el-form-item class="span-2">
          <el-input
            v-model="state.keyword"
            :placeholder="t('app.group.searchPlaceholder')"
            clearable
            @keyup.enter="state.reload()"
            @clear="state.reload()"
          />
        </el-form-item>
        <el-form-item>
          <el-select v-model="state.activeFilter" :placeholder="t('app.group.statusAll')" clearable>
            <el-option
              v-for="o in statusOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="state.reload()">{{ t('common.search') }}</el-button>
          <el-button @click="state.resetFilters()">{{ t('common.reset') }}</el-button>
        </el-form-item>
      </template>

      <template #toolbar>
        <span class="agroup__title">
          <b>{{ t('menu.app.group') }}</b>
          <span class="agroup__total">{{ t('common.total', {n: state.shownRows.length}) }}</span>
        </span>
        <el-button v-if="state.canCreate" type="primary" :icon="Plus" @click="state.openCreate()">
          {{ t('app.group.create') }}
        </el-button>
      </template>

      <el-table-column :label="t('app.group.col.name')" min-width="180">
        <template #default="{row}">
          <el-tooltip :content="`${row.name}（${row.code}）`" placement="top" :show-after="200">
            <span class="cell-app">
              <AppIcon :icon="row.icon" :name="row.name" size="sm" />
              <span class="cell-lines">
                <b>{{ row.name }}</b>
                <i class="u-mono">{{ row.code }}</i>
              </span>
            </span>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column :label="t('app.field.appCount')" width="90">
        <template #default="{row}">{{ row.app_count }}</template>
      </el-table-column>
      <el-table-column :label="t('app.field.description')" min-width="150" show-overflow-tooltip>
        <template #default="{row}">{{ row.description || '—' }}</template>
      </el-table-column>
      <el-table-column :label="t('app.field.sort')" width="150">
        <template #default="{row}">
          <span class="agroup__sort">
            <el-button
              link
              type="primary"
              :disabled="!state.canUpdate || row.id === state.shownRows[0]?.id"
              @click="state.move(row as AppGroup, -1)"
            >
              {{ t('app.group.moveUp') }}
            </el-button>
            <el-button
              link
              type="primary"
              :disabled="
                !state.canUpdate || row.id === state.shownRows[state.shownRows.length - 1]?.id
              "
              @click="state.move(row as AppGroup, 1)"
            >
              {{ t('app.group.moveDown') }}
            </el-button>
            <i>{{ row.sort }}</i>
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="t('app.field.status')" width="80">
        <template #default="{row}">
          <el-switch
            v-if="state.canUpdate"
            :model-value="row.is_active"
            @change="state.toggleActive(row as AppGroup)"
          />
          <StatusTag v-else v-bind="activeProps(row.is_active)" />
        </template>
      </el-table-column>
      <el-table-column :label="t('app.group.col.type')" width="90">
        <template #default="{row}">
          <StatusTag
            :label="row.is_builtin ? t('app.group.typeBuiltin') : t('app.group.typeCustom')"
            :tone="row.is_builtin ? 'info' : 'warn'"
          />
        </template>
      </el-table-column>
      <el-table-column :label="t('app.field.createdAt')" width="160">
        <template #default="{row}">{{ formatDateTime(row.created_at) }}</template>
      </el-table-column>
      <el-table-column :label="t('app.field.createdBy')" width="110" show-overflow-tooltip>
        <template #default="{row}">{{ createdBy(row as AppGroup) }}</template>
      </el-table-column>

      <template #actions="{row}">
        <span class="ops">
          <el-button
            v-if="state.canUpdate"
            link
            type="primary"
            @click="state.openEdit(row as AppGroup)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-button
            v-if="state.canDelete && !row.is_builtin"
            link
            type="danger"
            @click="state.askDelete(row as AppGroup)"
          >
            {{ t('common.delete') }}
          </el-button>
        </span>
      </template>
    </ListPage>

    <!-- 字段少（6 个）：用居中对话框而不是抽屉 -->
    <el-dialog
      v-model="state.formOpen"
      :title="state.formTitle"
      width="460px"
      align-center
      :close-on-click-modal="false"
      @closed="state.resetForm()"
    >
      <el-form class="agroup-form" label-position="top" @submit.prevent="state.submitForm()">
        <el-form-item :label="t('app.group.form.name')" required :error="state.fieldErrors.name">
          <el-input
            v-model="state.form.name"
            :placeholder="t('app.group.form.namePlaceholder')"
            maxlength="64"
          />
        </el-form-item>
        <el-form-item
          :label="t('app.group.form.code')"
          :required="state.editingId === null"
          :error="state.fieldErrors.code"
        >
          <el-input
            v-model="state.form.code"
            :placeholder="t('app.group.form.codePlaceholder')"
            :disabled="state.editingId !== null"
            maxlength="64"
            class="u-mono"
          />
        </el-form-item>
        <el-form-item :label="t('app.group.form.icon')">
          <el-input
            v-model="state.form.icon"
            :placeholder="t('app.group.form.iconPlaceholder')"
            maxlength="255"
          />
        </el-form-item>
        <el-form-item :label="t('app.field.description')">
          <el-input
            v-model="state.form.description"
            type="textarea"
            :rows="2"
            maxlength="255"
            :placeholder="t('app.group.form.descriptionPlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('app.field.sort')" :error="state.fieldErrors.sort">
          <el-input v-model="state.form.sort" inputmode="numeric" maxlength="9" />
          <span class="agroup-form__hint">{{ t('app.group.form.sortHint') }}</span>
        </el-form-item>
        <el-form-item :label="t('app.group.form.active')">
          <el-switch v-model="state.form.is_active" />
        </el-form-item>
        <p v-if="state.formError" class="agroup-form__error" role="alert">{{ state.formError }}</p>
      </el-form>
      <template #footer>
        <el-button :disabled="state.saving" @click="state.formOpen = false">{{
          t('common.cancel')
        }}</el-button>
        <el-button
          type="primary"
          :loading="state.saving"
          :disabled="!state.canSubmit"
          @click="state.submitForm()"
        >
          {{ t('common.save') }}
        </el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped lang="scss">
.agroup {
  &__title {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 10px;

    > b {
      font-size: 15px;
      font-weight: 700;
    }
  }

  &__total {
    font-size: 12.5px;
    color: var(--u-text-3);
  }

  &__sort {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    justify-content: start;
    gap: 4px;

    i {
      margin-left: 6px;
      font-size: 12px;
      font-style: normal;
      color: var(--u-text-3);
    }

    :deep(.el-button + .el-button) {
      margin-left: 0;
    }
  }
}

.cell-app {
  display: inline-grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 10px;
}

.cell-lines {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: 2px;

  b {
    overflow: hidden;
    font-size: 13.5px;
    font-weight: 650;
    line-height: 1.3;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  i {
    overflow: hidden;
    font-size: 11.5px;
    font-style: normal;
    line-height: 1.3;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.ops {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 4px;

  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}

.agroup-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);

  &__hint {
    display: block;
    width: 100%;
    margin-top: 4px;
    font-size: 12px;
    line-height: 1.6;
    color: var(--u-text-3);
  }

  &__error {
    margin: 8px 0 0;
    font-size: 13px;
    color: var(--u-danger);
  }
}
</style>
