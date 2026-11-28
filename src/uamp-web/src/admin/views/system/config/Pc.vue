<!-- 系统参数（PC 与平板，Element Plus）：左侧分组导航（吸顶、标出有修改的分组），右侧各分组的参数表；改过的参数标出来，底部吸着保存 / 撤销栏。整页在内容区里滚动。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import ConfigValuePc from './ConfigValuePc.vue'
import type {ConfigItem} from '@/types'
import type {SystemConfigPageState} from './useSystemConfig'

defineOptions({inheritAttrs: false})
const props = defineProps<SystemConfigPageState>()
const {t} = useI18n()
const state = useViewProps(props)

// 模板里拿到的行是表格的宽松类型：在这里收窄成 ConfigItem
const asItem = (row: unknown) => row as ConfigItem

const rowClass = ({row}: {row: unknown}) => {
  const item = row as ConfigItem
  if (item.is_readonly) return 'cfp__row--ro'
  if (state.isChanged(item.config_key)) return 'cfp__row--changed'
  return ''
}
</script>

<template>
  <div class="cfp">
    <div class="cfp__layout">
      <!-- 左侧分组导航：吸顶；有未保存修改的分组带一个点 -->
      <nav class="cfp__nav" aria-label="parameter groups">
        <button
          v-for="group in state.groups"
          :key="group.group"
          type="button"
          class="cfp__link"
          :class="{
            'cfp__link--on': state.current === group.group,
            'cfp__link--dirty': state.changedGroups.includes(group.group),
          }"
          @click="state.selectGroup(group.group)"
        >
          <span class="cfp__link-name">{{ group.label }}</span>
          <i class="cfp__link-count">{{
            t('system.config.itemsCount', {n: group.items.length})
          }}</i>
        </button>
      </nav>

      <!-- 右侧：每个分组一张卡，卡内是参数表 -->
      <div class="cfp__main">
        <div v-if="state.error" class="cfp__error" role="alert">
          <el-alert type="error" show-icon :closable="false" :title="state.error" />
          <el-button type="primary" plain @click="state.load()">{{ t('common.retry') }}</el-button>
        </div>

        <el-skeleton v-if="state.loading && !state.hasData" :rows="10" animated />

        <template v-else>
          <section
            v-for="group in state.groups"
            :key="group.group"
            :ref="(el) => state.registerGroup(group.group, el)"
            class="cfp__group"
          >
            <div class="cfp__group-head">
              <b>{{ group.label }}</b>
              <el-tag
                v-if="state.changedGroups.includes(group.group)"
                type="warning"
                effect="plain"
                round
                size="small"
              >
                {{ t('system.config.changedTag', {n: state.changedCount}) }}
              </el-tag>
            </div>
            <el-table
              :data="group.items"
              row-key="config_key"
              :row-class-name="rowClass"
              :empty-text="t('system.config.empty')"
            >
              <el-table-column :label="t('system.config.col.param')" min-width="240">
                <template #default="{row}">
                  <el-tooltip :disabled="!row.description" placement="top" :show-after="200">
                    <template #content>
                      <div class="cfp__tip">
                        <span class="u-mono">{{ row.config_key }}</span>
                        <span>{{ row.description }}</span>
                      </div>
                    </template>
                    <span class="cfp__param">
                      <b class="u-ellipsis">{{ row.label }}</b>
                      <code class="u-mono u-ellipsis">{{ row.config_key }}</code>
                    </span>
                  </el-tooltip>
                  <span v-if="row.is_readonly" class="cfp__ro-tag">{{
                    t('system.config.readonlyTag')
                  }}</span>
                </template>
              </el-table-column>
              <el-table-column :label="t('system.config.col.value')" min-width="330">
                <template #default="{row}">
                  <ConfigValuePc
                    :item="asItem(row)"
                    :value="state.draft[asItem(row).config_key]"
                    :disabled="asItem(row).is_readonly"
                    :min="state.rangeOf(asItem(row)).min"
                    :max="state.maxOf(asItem(row))"
                    :choices="state.choicesOf(asItem(row))"
                    @update:value="state.setDraft(asItem(row).config_key, $event)"
                  />
                  <span
                    v-if="!asItem(row).is_readonly && state.isRestored(asItem(row))"
                    class="cfp__restored-tag"
                  >
                    {{ t('system.config.restoredDefaultTag') }}
                  </span>
                  <span
                    v-if="
                      asItem(row).value_type === 'int' &&
                      state.rangeOf(asItem(row)).min !== undefined
                    "
                    class="cfp__hint"
                  >
                    {{
                      t('system.config.intRange', {
                        min: state.rangeOf(asItem(row)).min,
                        max: state.maxOf(asItem(row)) ?? '∞',
                      })
                    }}
                  </span>
                  <span
                    v-if="asItem(row).value_type === 'json' && !asItem(row).is_readonly"
                    class="cfp__hint"
                  >
                    {{ t('system.config.perLineHint') }}
                  </span>
                  <span v-if="state.itemError(asItem(row).config_key)" class="cfp__err">
                    {{ state.itemError(row.config_key) }}
                  </span>
                </template>
              </el-table-column>
              <el-table-column :label="t('system.config.col.type')" width="80">
                <template #default="{row}">{{ row.value_type }}</template>
              </el-table-column>
              <el-table-column
                :label="t('system.config.col.desc')"
                min-width="200"
                show-overflow-tooltip
              >
                <template #default="{row}">{{ row.description || '—' }}</template>
              </el-table-column>
            </el-table>
          </section>
          <p v-if="state.groups.length === 0 && !state.error" class="cfp__empty">
            {{ t('system.config.empty') }}
          </p>
        </template>
      </div>
    </div>

    <!-- 底部吸着的保存栏：改过的项数 + 撤销 + 保存 -->
    <div
      v-if="state.canUpdate"
      class="cfp__bar"
      :class="{'cfp__bar--dirty': state.changedCount > 0}"
    >
      <span class="cfp__bar-text">
        {{ state.changedCount > 0 ? t('system.config.changedTag', {n: state.changedCount}) : '—' }}
      </span>
      <div class="cfp__bar-acts">
        <el-button :disabled="state.changedCount === 0 || state.saving" @click="state.revert()">
          {{ t('system.config.revertBtn') }}
        </el-button>
        <el-button
          type="primary"
          :disabled="state.changedCount === 0"
          :loading="state.saving"
          @click="state.save()"
        >
          {{ t('system.config.saveBtn') }}
        </el-button>
      </div>
    </div>
  </div>
</template>

<style scoped lang="scss">
@use '../../../../styles/mixins' as *;

.cfp {
  @include page;

  gap: 16px;
}

.cfp__layout {
  display: grid;
  grid-template-columns: 208px minmax(0, 1fr);
  gap: 12px;
  align-items: start;
  min-width: 0;
}

.cfp__nav {
  position: sticky;
  top: 0;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 4px;
  padding: 10px;
  border: 1px solid #e7e9f6;
  border-radius: 14px;
  background: rgb(255 255 255 / 92%);
  backdrop-filter: blur(14px);
}

.cfp__link {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 8px;
  padding: 9px 12px;
  border: 0;
  border-radius: 10px;
  font: inherit;
  font-size: 13.5px;
  text-align: left;
  color: var(--u-text-2);
  background: none;
  cursor: pointer;

  &:focus-visible {
    outline: 2px solid var(--u-primary);
    outline-offset: -2px;
  }
}

.cfp__link-name {
  min-width: 0;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.cfp__link-count {
  font-size: 11.5px;
  font-style: normal;
  color: var(--u-text-3);
}

.cfp__link--dirty::before {
  content: '';
  position: absolute;
  top: 8px;
  right: 8px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--u-warning);
}

.cfp__link--on {
  color: #fff;
  font-weight: 700;
  background: var(--u-gradient);
  box-shadow: 0 8px 18px -10px rgb(91 108 255 / 85%);

  .cfp__link-count {
    color: rgb(255 255 255 / 85%);
  }
}

.cfp__main {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 12px;
  min-width: 0;
}

.cfp__error {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;

  .el-alert {
    border-radius: 12px;
  }
}

.cfp__group {
  @include card;

  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  padding: 14px 16px;
  scroll-margin-top: 12px; // 滚动定位时给吸顶导航留一点空隙
}

.cfp__group-head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 10px;

  > b {
    font-size: 14px;
    font-weight: 700;
  }
}

// 参数列的悬浮提示：键名 + 说明两行
.cfp__tip {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;

  span:first-child {
    font-size: 12px;
    color: rgb(255 255 255 / 72%);
  }
}

.cfp__param {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  min-width: 0;

  b {
    font-size: 13px;
    font-weight: 600;
  }

  code {
    font-size: 11.5px;
    color: var(--u-text-3);
  }
}

.cfp__ro-tag {
  display: inline-block;
  margin-top: 3px;
  padding: 0 7px;
  border: 1px solid #d6dde8;
  border-radius: 99px;
  font-size: 11px;
  line-height: 18px;
  color: #475569;
  background: #f1f5f9;
}

.cfp__restored-tag {
  display: inline-block;
  margin-top: 3px;
  padding: 0 7px;
  border: 1px solid #a9e7bd;
  border-radius: 99px;
  font-size: 11px;
  line-height: 18px;
  color: #15803d;
  background: #e9fbef;
}

.cfp__hint {
  display: block;
  margin-top: 3px;
  font-size: 11.5px;
  line-height: 1.4;
  color: var(--u-text-3);
}

.cfp__err {
  display: block;
  margin-top: 3px;
  font-size: 12px;
  line-height: 1.4;
  color: #be123c;
}

.cfp__empty {
  margin: 0;
  padding: 20px 0;
  font-size: 13px;
  color: var(--u-text-3);
  text-align: center;
}

// 改过的行整行淡黄底；只读行淡灰
.cfp__group :deep(tr.cfp__row--changed) {
  background: #fffbeb;
}

.cfp__group :deep(tr.cfp__row--ro) {
  background: #fafafa;
}

.cfp__bar {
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
  backdrop-filter: blur(14px);
  box-shadow: 0 12px 28px -18px rgb(76 81 191 / 55%);

  &--dirty {
    border-color: #c7d2fe;
    box-shadow:
      0 0 0 3px rgb(91 108 255 / 14%),
      0 12px 28px -18px rgb(76 81 191 / 55%);
  }
}

.cfp__bar-text {
  font-size: 13px;
  color: var(--u-text-2);
}

.cfp__bar-acts {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  gap: 10px;
}
</style>
