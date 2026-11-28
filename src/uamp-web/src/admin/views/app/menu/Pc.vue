<!-- 应用菜单管理（PC 与平板，Element Plus）：左边"分组 → 应用"编辑区（上移 / 下移、显示开关、分组归属），
     右边按一张授权码的授权范围实时预览门户效果；底部出现未保存修改的保存条。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import {useViewProps} from '@/composables/useViewProps'
import {codeLabel} from './useAppMenu'
import type {AppMenuPageState} from './useAppMenu'
import type {MenuApp} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AppMenuPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/** 应用行的分组选择器的当前值（所在分组的下标） */
function groupValue(app: MenuApp): number {
  return state.groupIndexOf(app)
}

function onGroupChange(app: MenuApp, index: number) {
  state.moveToGroup(app, index)
}

/** 预览分组头的小图标：取编辑树里同 id 分组的图标 */
function groupsIcon(id: number | null): string {
  return state.groups.find((g) => g.id === id)?.icon ?? ''
}

/** 预览的授权码选择：清除时回到"未选择"，只显示编辑区 */
function onPreviewChange(value: unknown) {
  void state.selectPreviewCode(typeof value === 'number' ? value : null)
}
</script>

<template>
  <div class="amenu">
    <!-- 请求失败：提示 + 重试 -->
    <div v-if="state.error" class="amenu__error" role="alert">
      <el-alert
        type="error"
        :title="state.error"
        :closable="false"
        show-icon
        class="amenu__error-alert"
      />
      <el-button @click="state.reload()">{{ t('common.retry') }}</el-button>
    </div>

    <el-skeleton v-else-if="state.loading" :rows="9" animated />

    <template v-else>
      <div class="amenu__split" :class="{'amenu__split--single': !state.canPreview}">
        <!-- 编辑区 -->
        <section class="amenu__card">
          <div class="amenu__head">
            <b>{{ t('app.menu.editorTitle') }}</b>
            <span class="amenu__head-hint">{{ t('app.menu.editorHint') }}</span>
          </div>

          <div v-for="(g, gi) in state.groups" :key="g.id ?? 'ungrouped'" class="amenu__group">
            <div class="amenu__group-head">
              <el-button
                link
                :disabled="gi === 0 || gi > state.lastRealIndex"
                @click="state.moveGroup(gi, -1)"
              >
                {{ t('app.group.moveUp') }}
              </el-button>
              <el-button link :disabled="gi >= state.lastRealIndex" @click="state.moveGroup(gi, 1)">
                {{ t('app.group.moveDown') }}
              </el-button>
              <AppIcon :icon="g.icon" :name="g.name" size="sm" />
              <el-tooltip :content="g.name" :disabled="!g.name" placement="top" :show-after="200">
                <b class="amenu__group-name">{{ g.name }}</b>
              </el-tooltip>
              <el-tag size="small" effect="plain" round>{{
                t('common.count.apps', {n: g.apps.length})
              }}</el-tag>
            </div>

            <div v-for="(a, ai) in g.apps" :key="a.id" class="amenu__row">
              <el-button link :disabled="ai === 0" @click="state.moveApp(gi, ai, -1)">
                {{ t('app.group.moveUp') }}
              </el-button>
              <el-button
                link
                :disabled="ai === g.apps.length - 1"
                @click="state.moveApp(gi, ai, 1)"
              >
                {{ t('app.group.moveDown') }}
              </el-button>
              <AppIcon :icon="a.icon" :name="a.name" size="sm" />
              <el-tooltip :content="`${a.name}（${a.code}）`" placement="top" :show-after="200">
                <span class="amenu__row-text">
                  <b>{{ a.name }}</b>
                  <i class="u-mono">{{ a.code }}</i>
                </span>
              </el-tooltip>
              <el-select
                size="small"
                class="amenu__row-select"
                :model-value="groupValue(a)"
                @change="onGroupChange(a, $event as number)"
              >
                <el-option
                  v-for="o in state.groupMoveOptions"
                  :key="o.value"
                  :label="o.label"
                  :value="o.value"
                />
              </el-select>
              <span class="amenu__row-show">
                <span>{{ t('app.menu.showInPortal') }}</span>
                <el-switch v-model="a.show_in_portal" size="small" />
              </span>
            </div>

            <p v-if="g.apps.length === 0" class="amenu__group-empty">
              {{ t('app.menu.emptyGroup') }}
            </p>
          </div>
        </section>

        <!-- 门户实时预览：按一张授权码的授权范围 -->
        <section v-if="state.canPreview" class="amenu__card">
          <div class="amenu__head">
            <b>{{ t('app.menu.previewTitle') }}</b>
            <el-select
              v-model="state.previewCodeId"
              class="amenu__preview-select"
              :placeholder="t('app.menu.previewPick')"
              :loading="state.codesLoading"
              filterable
              clearable
              @change="onPreviewChange"
            >
              <el-option v-for="c in state.codes" :key="c.id" :label="codeLabel(c)" :value="c.id" />
            </el-select>
          </div>
          <p class="amenu__scope">
            {{
              state.previewCodeId !== null
                ? t('app.menu.previewScope', {name: state.previewCodeName})
                : t('app.menu.previewPickHint')
            }}
          </p>

          <div v-if="state.previewLoading" class="amenu__preview-loading">
            {{ t('common.loading') }}
          </div>

          <template v-else-if="state.previewCodeId !== null">
            <div v-for="g in state.previewGroups" :key="g.id ?? 'ungrouped'" class="amenu__pgroup">
              <div class="amenu__pgroup-head">
                <AppIcon :icon="groupsIcon(g.id)" :name="g.name" size="xs" />
                <b>{{ g.name }}</b>
              </div>
              <div class="amenu__pgrid">
                <div v-for="a in g.apps" :key="a.id" class="amenu__pcard">
                  <AppIcon :icon="a.icon" :name="a.name" size="lg" round />
                  <el-tooltip :content="`${a.name}（${a.code}）`" placement="top" :show-after="200">
                    <b>{{ a.name }}</b>
                  </el-tooltip>
                  <code class="u-mono">{{ a.code }}</code>
                </div>
              </div>
            </div>
            <el-empty
              v-if="state.previewGroups.length === 0"
              :description="t('app.menu.previewEmpty')"
              :image-size="80"
            />
            <p v-else class="amenu__scope">
              {{ t('app.menu.previewCount', {n: state.previewCount}) }}
            </p>
          </template>
        </section>
      </div>

      <!-- 未保存修改的保存条：粘在内容区底部 -->
      <div class="amenu__bar" :class="{'amenu__bar--on': state.dirty}">
        <span class="amenu__bar-note">
          {{ state.dirty ? t('app.menu.unsaved') : t('app.menu.savedNote') }}
        </span>
        <span class="amenu__bar-acts">
          <el-button :disabled="!state.dirty" @click="state.revert()">{{
            t('app.menu.revert')
          }}</el-button>
          <el-button
            v-if="state.canSave"
            type="primary"
            :loading="state.saving"
            :disabled="!state.dirty"
            @click="state.save()"
          >
            {{ t('common.save') }}
          </el-button>
        </span>
      </div>
    </template>
  </div>
</template>

<style scoped lang="scss">
@use '../../../../styles/mixins' as *;
@use '../../../../styles/breakpoints' as *;

.amenu {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 12px;

  &__error {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 12px;

    .amenu__error-alert {
      border-radius: 12px;
    }
  }

  &__split {
    display: grid;
    grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
    align-items: start;
    gap: 12px;

    &--single {
      grid-template-columns: minmax(0, 1fr);
    }
  }

  &__card {
    @include card;

    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: 4px;
    min-width: 0;
    padding: 14px 16px 16px;
  }

  &__head {
    @include card-head;

    > b {
      font-weight: 700;
    }
  }

  &__head-hint {
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__preview-select {
    min-width: 200px;
  }

  &__scope {
    margin: 0 0 8px;
    font-size: 12.5px;
    color: var(--u-text-3);
  }

  &__preview-loading {
    padding: 20px 0;
    font-size: 13px;
    color: var(--u-text-3);
    text-align: center;
  }

  &__group {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 2px;
    padding: 8px 0 10px;
    border-top: 1px solid #eef0f8;

    &:first-of-type {
      padding-top: 0;
      border-top: 0;
    }
  }

  &__group-head {
    display: grid;
    grid-template-columns: max-content max-content auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    padding: 2px 4px 6px;
    font-size: 14px;

    :deep(.el-button + .el-button) {
      margin-left: 0;
    }
  }

  &__group-name {
    overflow: hidden;
    font-weight: 700;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__group-empty {
    margin: 0;
    padding: 6px 4px 6px 44px;
    font-size: 12.5px;
    color: var(--u-text-3);
  }

  &__row {
    display: grid;
    grid-template-columns: max-content max-content auto minmax(0, 1fr) 140px max-content;
    align-items: center;
    gap: 8px;
    padding: 4px 6px 4px 4px;
    border-radius: 10px;

    :deep(.el-button + .el-button) {
      margin-left: 0;
    }

    @include tablet-down {
      grid-template-columns: max-content max-content auto minmax(0, 1fr) 110px max-content;
    }
  }

  &__row-text {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 13.5px;
      font-weight: 650;
      white-space: nowrap;
      text-overflow: ellipsis;
    }

    i {
      overflow: hidden;
      font-size: 11.5px;
      font-style: normal;
      color: var(--u-text-3);
      white-space: nowrap;
      text-overflow: ellipsis;
    }
  }

  &__row-show {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__pgroup {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: start;
    gap: 8px;
    padding: 10px 0;
    border-top: 1px solid #eef0f8;
  }

  &__pgroup-head {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 8px;
    font-size: 14px;
  }

  &__pgrid {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 10px;
    width: 100%;
  }

  &__pcard {
    @include card;

    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: start;
    gap: 4px;
    min-width: 0;
    padding: 12px;

    b {
      max-width: 100%;
      margin-top: 2px;
      overflow: hidden;
      font-size: 14px;
      font-weight: 700;
      white-space: nowrap;
      text-overflow: ellipsis;
    }

    code {
      overflow: hidden;
      max-width: 100%;
      font-size: 11.5px;
      color: var(--u-text-3);
      white-space: nowrap;
      text-overflow: ellipsis;
    }
  }

  // 保存条：粘在内容区底部，有修改时高亮
  &__bar {
    position: sticky;
    bottom: 12px;
    z-index: 5;
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 12px;
    padding: 10px 12px 10px 16px;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 94%);
    box-shadow: 0 12px 28px -18px rgb(76 81 191 / 55%);

    &--on {
      border-color: #c7d2fe;
      box-shadow:
        0 0 0 3px rgb(91 108 255 / 14%),
        0 12px 28px -18px rgb(76 81 191 / 55%);
    }

    :deep(.el-button + .el-button) {
      margin-left: 0;
    }
  }

  &__bar-note {
    overflow: hidden;
    font-size: 12.5px;
    color: var(--u-text-2);
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__bar-acts {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 10px;
  }
}
</style>
