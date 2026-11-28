<!-- 授权权限分配（PC 与平板，Element Plus）：按授权码 / 按应用两个视角。
     左侧是可搜索的对象列表，右侧按分组勾选（勾分组 = 全选组内应用；停用的应用置灰并保留已有勾选），
     底部是"将影响 N 个在线会话"与保存按钮。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {Key, Search, Warning} from '@element-plus/icons-vue'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {activeProps, statusProps} from '@/utils/dict'
import type {AuthAssignPageState} from './useAuthAssign'
import type {AssignTreeGroup} from './useAuthAssign'
import type {Application, AuthCode} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AuthAssignPageState>()
const {t} = useI18n()
const state = useViewProps(props)

function codeStatusProps(row: AuthCode) {
  return statusProps('code', row.status)
}

function appActiveProps(row: Application) {
  return activeProps(row.is_active)
}

function isCurrentCode(row: AuthCode): boolean {
  return row.id === state.currentCodeId
}

function isCurrentApp(row: Application): boolean {
  return row.id === state.currentAppId
}

/** 面板标题：当前对象 + 可访问的应用 / 已授权的授权码 */
function rightTitle(): string {
  if (state.mode === 'code') return t('auth.assign.appsOf', {name: state.currentName})
  return t('auth.assign.codesOf', {name: state.currentName})
}

function groupAllProps(group: AssignTreeGroup) {
  return {
    'model-value': state.isGroupAll(group),
    indeterminate: state.isGroupSome(group) && !state.isGroupAll(group),
  }
}
</script>

<template>
  <div class="assign">
    <div class="assign__head">
      <el-radio-group :model-value="state.mode" @change="state.setMode($event as 'code' | 'app')">
        <el-radio-button value="code">{{ t('auth.assign.byCode') }}</el-radio-button>
        <el-radio-button value="app">{{ t('auth.assign.byApp') }}</el-radio-button>
      </el-radio-group>
      <span class="assign__hint">
        {{ state.mode === 'code' ? t('auth.assign.byCodeHint') : t('auth.assign.byAppHint') }}
      </span>
    </div>

    <div class="assign__split">
      <!-- 左侧：对象列表 -->
      <section class="assign__panel assign__panel--left">
        <el-input
          v-model="state.keyword"
          :placeholder="
            state.mode === 'code' ? t('auth.assign.searchCode') : t('auth.assign.searchApp')
          "
          :prefix-icon="Search"
          clearable
        />
        <div v-if="state.listError" class="assign__error" role="alert">
          <span>{{ state.listError }}</span>
          <el-button size="small" @click="state.reloadList()">{{ t('common.retry') }}</el-button>
        </div>
        <div v-else-if="state.listLoading" class="assign__loading">{{ t('common.loading') }}</div>
        <el-empty
          v-else-if="state.mode === 'code' && state.shownCodes.length === 0"
          :description="t('auth.assign.noCodes')"
          :image-size="64"
        />
        <el-empty
          v-else-if="state.mode === 'app' && state.shownApps.length === 0"
          :description="t('auth.assign.noApps')"
          :image-size="64"
        />
        <ul v-else class="assign__list">
          <template v-if="state.mode === 'code'">
            <li
              v-for="row in state.shownCodes"
              :key="row.id"
              class="assign__item"
              :class="{'assign__item--on': isCurrentCode(row)}"
              @click="state.selectCode(row.id)"
            >
              <span class="assign__tile" aria-hidden="true"
                ><el-icon><Key /></el-icon
              ></span>
              <el-tooltip
                :content="`${row.name}（${row.code_hint}）`"
                placement="top"
                :show-after="200"
              >
                <span class="assign__item-text">
                  <b>{{ row.name }}</b>
                  <i class="u-mono">{{ row.code_hint }}</i>
                </span>
              </el-tooltip>
              <StatusTag v-bind="codeStatusProps(row)" />
            </li>
          </template>
          <template v-else>
            <li
              v-for="row in state.shownApps"
              :key="row.id"
              class="assign__item"
              :class="{'assign__item--on': isCurrentApp(row)}"
              @click="state.selectApp(row.id)"
            >
              <AppIcon :icon="row.icon" :name="row.name" size="sm" />
              <el-tooltip
                :content="`${row.name}（${row.access_path ?? row.code}）`"
                placement="top"
                :show-after="200"
              >
                <span class="assign__item-text">
                  <b>{{ row.name }}</b>
                  <i class="u-mono">{{ row.access_path ?? row.code }}</i>
                </span>
              </el-tooltip>
              <StatusTag v-bind="appActiveProps(row)" />
            </li>
          </template>
        </ul>
      </section>

      <!-- 右侧：勾选区 -->
      <section class="assign__panel assign__panel--right">
        <div class="assign__rhead">
          <b>{{ rightTitle() }}</b>
          <el-tag size="small" effect="plain" round>{{
            t('common.count.selected', {n: state.checkedCount})
          }}</el-tag>
        </div>

        <div v-if="!state.currentCodeId && !state.currentAppId" class="assign__empty-hint">
          <el-empty :description="t('auth.assign.pickFirst')" :image-size="72" />
        </div>
        <div v-else-if="state.rightLoading" class="assign__loading">{{ t('common.loading') }}</div>
        <div v-else-if="state.rightError" class="assign__error" role="alert">
          <span>{{ state.rightError }}</span>
          <el-button size="small" @click="state.reloadRight()">{{ t('common.retry') }}</el-button>
        </div>

        <!-- 按授权码：应用树（分组行全选，应用复选；停用的置灰但保留勾选） -->
        <div v-else-if="state.mode === 'code'" class="assign__tree">
          <template v-for="group in state.treeGroups" :key="group.id ?? 'ungrouped'">
            <div class="assign__tree-group">
              <el-checkbox
                v-bind="groupAllProps(group)"
                @change="state.toggleGroup(group, $event as boolean)"
              >
                {{ group.name }}
              </el-checkbox>
            </div>
            <div class="assign__tree-apps">
              <el-checkbox
                v-for="app in group.apps"
                :key="app.id"
                :model-value="state.isAppChecked(app.id)"
                :disabled="app.disabled"
                @change="state.toggleApp(app.id, $event as boolean)"
              >
                {{ app.name }}
              </el-checkbox>
            </div>
          </template>
        </div>

        <!-- 按应用：授权码复选列表 -->
        <div v-else class="assign__codes">
          <label
            v-for="row in state.codes"
            :key="row.id"
            class="assign__code-row"
            :class="{'assign__code-row--on': state.isCodeChecked(row.id)}"
          >
            <el-checkbox
              :model-value="state.isCodeChecked(row.id)"
              @change="state.toggleCode(row.id)"
            />
            <el-tooltip
              :content="`${row.name}（${row.code_hint}）`"
              placement="top"
              :show-after="200"
            >
              <span class="assign__item-text">
                <b>{{ row.name }}</b>
                <i class="u-mono">{{ row.code_hint }}</i>
              </span>
            </el-tooltip>
            <StatusTag v-bind="codeStatusProps(row)" />
            <span class="assign__code-online">
              {{ t('auth.assign.onlineOf', {n: row.online_sessions}) }}
            </span>
          </label>
        </div>

        <div class="assign__foot">
          <span class="assign__impact">
            <el-icon><Warning /></el-icon>
            {{ state.impactText }}
          </span>
          <el-button
            type="primary"
            :loading="state.saving"
            :disabled="!state.canAssign"
            @click="state.save()"
          >
            {{ t('auth.assign.save') }}
          </el-button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use '../../../../styles/mixins' as *;

.assign {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  gap: 12px;
  height: 100%;
  min-height: 0;

  &__head {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: center;
    gap: 12px;
    padding: 2px 2px 0;
  }

  &__hint {
    overflow: hidden;
    font-size: 12.5px;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__split {
    display: grid;
    grid-template-columns: 300px minmax(0, 1fr);
    gap: 12px;
    min-height: 0;
  }

  &__panel {
    @include card;

    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    gap: 10px;
    min-width: 0;
    min-height: 0;
    padding: 14px 16px;

    &--left {
      grid-template-rows: auto minmax(0, 1fr);
    }

    &--right {
      grid-template-rows: auto minmax(0, 1fr) auto;
    }
  }

  &__list {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: 4px;
    margin: 0;
    padding: 0;
    overflow: auto;
    overscroll-behavior: contain;
    list-style: none;
  }

  &__item {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    padding: 8px 10px;
    border: 1px solid transparent;
    border-radius: 10px;
    cursor: pointer;
    transition: background 0.15s;

    &--on {
      border-color: #c3caff;
      background: linear-gradient(135deg, #eef0ff, #f6ecff);
      box-shadow: inset 3px 0 0 var(--u-primary);
    }
  }

  &__tile {
    display: inline-grid;
    place-content: center;
    width: 30px;
    height: 30px;
    border-radius: 9px;
    font-size: 15px;
    color: #6d28d9;
    background: linear-gradient(135deg, #b69cff, #8b5cf6);
    box-shadow: 0 8px 16px -8px rgb(139 92 246 / 55%);
  }

  &__item-text {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;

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

  &__rhead {
    @include card-head;

    margin-bottom: 0;

    > b {
      overflow: hidden;
      font-weight: 700;
      white-space: nowrap;
      text-overflow: ellipsis;
    }
  }

  &__empty-hint {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: center;
    justify-items: center;
    min-height: 0;
  }

  &__loading {
    padding: 24px 0;
    font-size: 13px;
    color: var(--u-text-3);
    text-align: center;
  }

  &__error {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 12px;
    padding: 12px;
    border: 1px solid #fbc9d3;
    border-radius: 12px;
    font-size: 13px;
    color: #be123c;
    background: #fff3f4;
  }

  &__tree {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: 6px;
    min-height: 0;
    padding: 10px 12px;
    overflow: auto;
    overscroll-behavior: contain;
    border: 1px solid #eef0f8;
    border-radius: 12px;
    background: #fafbff;
  }

  &__tree-group {
    padding: 4px 0 2px;
    font-weight: 700;
  }

  &__tree-apps {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(200px, 1fr));
    gap: 2px 12px;
    padding: 0 0 6px 24px;
    border-bottom: 1px dashed #eceefa;
  }

  &__codes {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: 6px;
    min-height: 0;
    overflow: auto;
    overscroll-behavior: contain;
  }

  &__code-row {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) max-content max-content;
    align-items: center;
    gap: 10px;
    padding: 8px 10px;
    border: 1px solid #eef0f8;
    border-radius: 10px;
    cursor: pointer;

    &--on {
      border-color: #c3caff;
      background: #f2f3ff;
    }
  }

  &__code-online {
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__foot {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 14px;
    padding-top: 10px;
    border-top: 1px solid #eef0f8;
  }

  &__impact {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    justify-content: start;
    gap: 5px;
    font-size: 12.5px;
    color: #b45309;
  }
}

@media (hover: hover) {
  .assign__item:hover {
    background: #f3f5ff;
  }
}
</style>
