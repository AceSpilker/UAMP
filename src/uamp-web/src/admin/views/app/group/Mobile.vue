<!-- 应用分组（手机，Vant）：分组卡片列表（接口不分页，关键字与状态本地过滤），新增 / 编辑用底部弹层，
     行内操作是"编辑 + 更多"（上移 / 下移 / 删除）。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import FormSheet from '@/components/mobile/FormSheet/FormSheet.vue'
import {useViewProps} from '@/composables/useViewProps'
import {activeProps} from '@/utils/dict'
import type {AppGroupPageState, GroupRow} from './useAppGroup'
import type {AppGroup} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AppGroupPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/* ---------- 检索区的状态下拉 ---------- */
const statusFilterOptions = computed(() => [
  {text: t('app.group.statusAll'), value: ''},
  {text: activeProps(true).label, value: 'true'},
  {text: activeProps(false).label, value: 'false'},
])

/** 创建人：显示名（系统创建或查不到时为 —） */
function createdBy(row: AppGroup): string {
  const value = (row as GroupRow).created_by_name
  return value ?? '—'
}

/* ---------- 行内"更多"操作 ---------- */
interface SheetAction {
  key: 'up' | 'down' | 'delete'
  name: string
  color?: string
  disabled?: boolean
}

const sheetOpen = ref(false)
const sheetRow = ref<AppGroup | null>(null)
const sheetActions = computed<SheetAction[]>(() => {
  const row = sheetRow.value
  if (!row) return []
  const list = state.shownRows
  const idx = list.findIndex((g) => g.id === row.id)
  const items: SheetAction[] = [
    {key: 'up', name: t('app.group.moveUp'), disabled: idx <= 0},
    {key: 'down', name: t('app.group.moveDown'), disabled: idx < 0 || idx >= list.length - 1},
  ]
  // 内置分组不可删除：面板里直接不给这一项
  if (state.canDelete && !row.is_builtin)
    items.push({key: 'delete', name: t('common.delete'), color: '#dc2626'})
  return items
})

function openSheet(row: AppGroup) {
  sheetRow.value = row
  sheetOpen.value = true
}

function onSheetSelect(action: SheetAction) {
  const row = sheetRow.value
  sheetOpen.value = false
  if (!row || action.disabled) return
  if (action.key === 'up') void state.move(row, -1)
  else if (action.key === 'down') void state.move(row, 1)
  else if (action.key === 'delete') void state.askDelete(row)
}
</script>

<template>
  <div class="agm">
    <!-- 检索区固定：搜索 + 新增；下面的卡片列表在页面内容区里滚动（接口不分页） -->
    <div class="agm__search">
      <van-search
        v-model="state.keyword"
        shape="round"
        :placeholder="t('app.group.searchPlaceholder')"
        @search="state.reload()"
        @clear="state.reload()"
      />
      <van-dropdown-menu>
        <van-dropdown-item v-model="state.activeFilter" :options="statusFilterOptions" />
      </van-dropdown-menu>
      <div class="agm__tools">
        <span class="agm__count">{{ t('common.total', {n: state.shownRows.length}) }}</span>
        <van-button
          v-if="state.canCreate"
          size="small"
          type="primary"
          icon="plus"
          @click="state.openCreate()"
        >
          {{ t('app.group.create') }}
        </van-button>
      </div>
    </div>

    <!-- 请求失败：提示 + 重试 -->
    <div v-if="state.error" class="agm__error" role="alert">
      <van-icon name="warning-o" aria-hidden="true" />
      <span class="agm__error-text">{{ state.error }}</span>
      <van-button size="small" type="primary" plain @click="state.reload()">{{
        t('common.retry')
      }}</van-button>
    </div>

    <van-skeleton
      v-else-if="state.loading && state.rows.length === 0"
      :row="6"
      class="agm__skeleton"
    />

    <van-empty v-else-if="state.shownRows.length === 0" :description="t('common.noData')" />

    <template v-else>
      <article v-for="row in state.shownRows" :key="row.id" class="agm__card">
        <div class="agm__top">
          <AppIcon :icon="row.icon" :name="row.name" />
          <div class="agm__text">
            <b>{{ row.name }}</b>
            <i class="u-mono">{{ row.code }}</i>
          </div>
          <StatusTag
            :label="row.is_builtin ? t('app.group.typeBuiltin') : t('app.group.typeCustom')"
            :tone="row.is_builtin ? 'info' : 'warn'"
          />
        </div>
        <div class="agm__fields">
          <span>
            <i>{{ t('app.field.appCount') }}</i>
            <b>{{ row.app_count }}</b>
          </span>
          <span>
            <i>{{ t('app.field.sort') }}</i>
            <b>{{ row.sort }}</b>
          </span>
          <span>
            <i>{{ t('app.field.createdBy') }}</i>
            <b>{{ createdBy(row) }}</b>
          </span>
          <span>
            <i>{{ t('app.field.status') }}</i>
            <b>
              <van-switch
                v-if="state.canUpdate"
                :model-value="row.is_active"
                size="22px"
                @update:model-value="state.toggleActive(row)"
              />
              <StatusTag v-else v-bind="{label: t('common.status.active.enabled'), tone: 'ok'}" />
            </b>
          </span>
          <span v-if="row.description" class="wide">
            <i>{{ t('app.field.description') }}</i>
            <b>{{ row.description }}</b>
          </span>
        </div>
        <div class="agm__acts">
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
            v-if="state.canUpdate || (state.canDelete && !row.is_builtin)"
            size="small"
            plain
            icon="ellipsis"
            @click="openSheet(row)"
          />
        </div>
      </article>
    </template>

    <!-- 行内"更多"：从底部弹出 -->
    <van-action-sheet
      :show="sheetOpen"
      :actions="sheetActions"
      close-on-click-action
      :cancel-text="t('common.cancel')"
      @select="onSheetSelect"
      @update:show="sheetOpen = $event"
    />

    <!-- 字段少：底部弹层表单 -->
    <FormSheet
      v-model="state.formOpen"
      :title="state.formTitle"
      :saving="state.saving"
      @submit="state.submitForm()"
    >
      <div class="agm-form">
        <van-cell-group inset>
          <van-field
            v-model="state.form.name"
            :label="t('app.group.form.name')"
            :placeholder="t('app.group.form.namePlaceholder')"
            :error-message="state.fieldErrors.name"
            required
            clearable
            maxlength="64"
          />
          <van-field
            v-model="state.form.code"
            :label="t('app.group.form.code')"
            :placeholder="t('app.group.form.codePlaceholder')"
            :error-message="state.fieldErrors.code"
            :required="state.editingId === null"
            :readonly="state.editingId !== null"
            clearable
            maxlength="64"
            class="u-mono"
          />
          <van-field
            v-model="state.form.icon"
            :label="t('app.group.form.icon')"
            :placeholder="t('app.group.form.iconPlaceholder')"
            clearable
            maxlength="255"
          />
          <van-field
            v-model="state.form.description"
            :label="t('app.field.description')"
            type="textarea"
            rows="2"
            autosize
            maxlength="255"
            :placeholder="t('app.group.form.descriptionPlaceholder')"
          />
          <van-field
            v-model="state.form.sort"
            :label="t('app.field.sort')"
            :error-message="state.fieldErrors.sort"
            type="number"
            maxlength="9"
          />
          <van-cell :title="t('app.group.form.active')">
            <template #right-icon>
              <van-switch v-model="state.form.is_active" size="22px" />
            </template>
          </van-cell>
        </van-cell-group>
        <p class="agm-form__hint">{{ t('app.group.form.sortHint') }}</p>
        <p v-if="state.formError" class="agm-form__error" role="alert">{{ state.formError }}</p>
      </div>
    </FormSheet>
  </div>
</template>

<style scoped lang="scss">
.agm {
  min-height: 100%;

  &__search {
    position: sticky;
    top: 0;
    z-index: 2;
    background: rgb(255 255 255 / 96%);
  }

  &__tools {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    padding: 0 16px 8px;

    :deep(.van-button) {
      height: 40px;
      padding: 0 16px;
    }
  }

  &__count {
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__error {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    margin: 12px 16px 0;
    padding: 10px 12px;
    border-radius: 12px;
    font-size: 13px;
    color: #be123c;
    background: #ffe9ec;
  }

  &__error-text {
    min-width: 0;
  }

  &__skeleton {
    margin: 12px 16px;
  }

  &__card {
    margin: 10px 16px 0;
    padding: 12px 12px 0;
    overflow: hidden;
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

  &__text {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 15px;
      font-weight: 700;
      white-space: nowrap;
      text-overflow: ellipsis;
    }

    i {
      font-size: 12px;
      color: var(--u-text-3);
    }
  }

  &__fields {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 6px 12px;
    margin-top: 8px;

    > span {
      display: grid;
      grid-template-columns: max-content minmax(0, 1fr);
      gap: 6px;
      min-width: 0;
      font-size: 12.5px;
    }

    > span.wide {
      grid-column: 1 / -1;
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

  &__acts {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    justify-content: end;
    gap: 8px;
    margin-top: 10px;
    padding: 10px 0;
    border-top: 1px dashed #e8ebf5;

    :deep(.van-button) {
      height: 40px;
      padding: 0 14px;
    }
  }
}

.agm-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  padding-bottom: 8px;

  &__hint {
    margin: 8px 32px 0;
    font-size: 12px;
    line-height: 1.6;
    color: var(--u-text-3);
  }

  &__error {
    margin: 10px 16px 0;
    font-size: 13px;
    color: var(--u-danger);
  }
}
</style>
