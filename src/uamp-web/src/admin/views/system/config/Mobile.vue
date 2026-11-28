<!-- 系统参数（手机，Vant）：按分组折叠展示（默认展开第一组）；布尔参数直接给开关，其余点值从底部弹层编辑；改过的参数高亮，底部吸着保存 / 撤销栏。 -->
<script setup lang="ts">
import {computed, ref, watch} from 'vue'
import {useI18n} from 'vue-i18n'
import CardList from '@/components/mobile/CardList/CardList.vue'
import FormSheet from '@/components/mobile/FormSheet/FormSheet.vue'
import {useViewProps} from '@/composables/useViewProps'
import type {ConfigGroup} from '@/types'
import type {SystemConfigPageState} from './useSystemConfig'

defineOptions({inheritAttrs: false})
const props = defineProps<SystemConfigPageState>()
const {t} = useI18n()
const state = useViewProps(props)

// 打开的折叠分组：数据到位后自动展开第一组（只做一次，之后尊重用户操作）
const opened = ref<string[]>([])
const autoOpened = ref(false)

watch(
  () => state.groups,
  (groups) => {
    if (!autoOpened.value && groups.length > 0) {
      opened.value = [groups[0].group]
      autoOpened.value = true
    }
  },
  {immediate: true},
)

function onCollapseChange(names: unknown) {
  opened.value = Array.isArray(names) ? names.map(String) : [String(names)]
}

const groupCount = (group: ConfigGroup) =>
  group.items.filter((item) => state.isChanged(item.config_key)).length

/** 手机编辑弹层里的值（字符串形态；提交时按类型转换） */
const sheetChoices = computed(() => (state.editTarget ? state.choicesOf(state.editTarget) : []))
const sheetIsInt = computed(() => state.editTarget?.value_type === 'int')
const sheetIsJson = computed(() => state.editTarget?.value_type === 'json')

const editFieldModel = computed<string>({
  get: () => String(state.editValue ?? ''),
  set: (value) => {
    state.editValue = value
  },
})
</script>

<template>
  <div class="cfm">
    <CardList
      v-model:loading="state.loading"
      v-model:refreshing="state.refreshing"
      :finished="true"
      :empty="state.groups.length === 0 && !state.error"
      :empty-text="t('system.config.empty')"
      :error="state.error"
      @refresh="state.refresh()"
    >
      <template #search>
        <!-- 提示条：按分组展示参数，内置参数只读（原型图 59） -->
        <van-notice-bar
          wrapable
          :scrollable="false"
          left-icon="info-o"
          :text="t('system.config.groupHint')"
          class="cfm__notice"
        />
      </template>

      <div v-if="state.error" class="cfm__error" role="alert">
        <van-icon name="warning-o" aria-hidden="true" />
        <span class="cfm__error-text">{{ state.error }}</span>
        <van-button size="small" type="primary" plain @click="state.load()">
          {{ t('common.retry') }}
        </van-button>
      </div>

      <van-skeleton v-if="state.loading && !state.hasData" :row="6" class="cfm__card" />

      <template v-else>
        <van-collapse
          :model-value="opened"
          class="cfm__collapse"
          @update:model-value="onCollapseChange"
        >
          <van-collapse-item
            v-for="group in state.groups"
            :key="group.group"
            :name="group.group"
            :title="group.label"
            :value="
              groupCount(group) > 0
                ? t('system.config.changedTag', {n: groupCount(group)})
                : t('system.config.itemsCount', {n: group.items.length})
            "
          >
            <div
              v-for="item in group.items"
              :key="item.config_key"
              class="cfm__item"
              :class="{
                'cfm__item--changed': state.isChanged(item.config_key),
                'cfm__item--ro': item.is_readonly,
              }"
            >
              <div class="cfm__text">
                <b>{{ item.label }}</b>
                <code class="u-mono">{{ item.config_key }}</code>
                <i v-if="item.description">{{ item.description }}</i>
                <span v-if="item.is_readonly" class="cfm__ro-tag">{{
                  t('system.config.readonlyTag')
                }}</span>
                <span v-else-if="state.isRestored(item)" class="cfm__restored-tag">{{
                  t('system.config.restoredDefaultTag')
                }}</span>
                <span v-if="state.itemError(item.config_key)" class="cfm__err">
                  {{ state.itemError(item.config_key) }}
                </span>
              </div>
              <!-- bool：开关直接在行上 -->
              <van-switch
                v-if="item.value_type === 'bool' && !item.is_readonly"
                :model-value="Boolean(state.draft[item.config_key])"
                size="22"
                :aria-label="item.label"
                @update:model-value="state.setDraft(item.config_key, $event)"
              />
              <!-- 其余：点值弹出编辑 -->
              <button
                v-else
                type="button"
                class="cfm__val"
                :disabled="item.is_readonly"
                @click="state.openEdit(item)"
              >
                <span class="cfm__val-text" :class="{'u-mono': item.value_type !== 'bool'}">{{
                  String(state.draft[item.config_key] ?? '') || '—'
                }}</span>
                <van-icon v-if="!item.is_readonly" name="arrow" aria-hidden="true" />
              </button>
            </div>
          </van-collapse-item>
        </van-collapse>

        <!-- 底部吸着的保存 / 撤销栏（贴底避开 Home 条） -->
        <div
          v-if="state.canUpdate"
          class="cfm__bar"
          :class="{'cfm__bar--dirty': state.changedCount > 0}"
        >
          <span class="cfm__bar-text">
            {{
              state.changedCount > 0 ? t('system.config.changedTag', {n: state.changedCount}) : '—'
            }}
          </span>
          <div class="cfm__bar-acts">
            <van-button
              plain
              type="primary"
              round
              :disabled="state.changedCount === 0 || state.saving"
              @click="state.revert()"
            >
              {{ t('system.config.revertBtn') }}
            </van-button>
            <van-button
              type="primary"
              round
              :disabled="state.changedCount === 0"
              :loading="state.saving"
              @click="state.save()"
            >
              {{ t('system.config.saveBtn') }}
            </van-button>
          </div>
        </div>
        <div class="cfm__bottom"></div>
      </template>
    </CardList>

    <!-- 参数值编辑：底部表单弹层（editTarget 非空时打开；关掉即清空目标） -->
    <FormSheet
      :model-value="state.editTarget !== null"
      :title="t('system.config.editTitle')"
      @update:model-value="state.editTarget = $event ? state.editTarget : null"
      @submit="state.submitEdit()"
    >
      <template v-if="state.editTarget">
        <div class="cfm__sheet-meta">
          <b>{{ state.editTarget.label }}</b>
          <code class="u-mono">{{ state.editTarget.config_key }}</code>
          <i v-if="state.editTarget.description">{{ state.editTarget.description }}</i>
        </div>
        <van-cell-group inset>
          <template v-if="sheetChoices.length > 0">
            <van-cell :title="state.editTarget.label" :border="false">
              <template #label>
                <van-radio-group
                  :model-value="String(state.editValue ?? '')"
                  direction="horizontal"
                  @update:model-value="state.editValue = String($event)"
                >
                  <van-radio v-for="choice in sheetChoices" :key="choice" :name="choice">
                    {{ choice }}
                  </van-radio>
                </van-radio-group>
              </template>
            </van-cell>
          </template>
          <van-field
            v-else-if="sheetIsInt"
            v-model="editFieldModel"
            type="digit"
            inputmode="numeric"
            :label="t('system.config.col.value')"
            :error-message="state.editError"
            :placeholder="
              t('system.config.intRange', {
                min: state.rangeOf(state.editTarget).min ?? 1,
                max: state.maxOf(state.editTarget) ?? 9999,
              })
            "
          />
          <van-field
            v-else-if="sheetIsJson"
            v-model="editFieldModel"
            type="textarea"
            rows="4"
            autosize
            class="cfm__mono-field"
            :label="t('system.config.col.value')"
            :error-message="state.editError"
            :placeholder="t('system.config.perLineHint')"
          />
          <van-field
            v-else
            v-model="editFieldModel"
            clearable
            :label="t('system.config.col.value')"
          />
        </van-cell-group>
      </template>
    </FormSheet>
  </div>
</template>

<style scoped lang="scss">
.cfm {
  position: relative;
  min-width: 0;
  height: 100%;

  // 参数列表不分页
  :deep(.van-list__finished-text) {
    display: none;
  }

  &__notice {
    border-radius: 12px;
    margin: 10px 16px 0;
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

  &__collapse {
    margin: 10px 16px 0;
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
  }

  &__item {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    padding: 10px 16px;
    border-top: 1px solid #f1f2f8;

    &--changed {
      background: #fffbeb;
    }

    &--ro {
      background: #fafafa;
    }
  }

  &__text {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: start;
    gap: 1px;
    min-width: 0;

    b {
      font-size: 13.5px;
      font-weight: 600;
    }

    code {
      font-size: 11px;
      color: var(--u-text-3);
      overflow-wrap: anywhere;
    }

    i {
      font-size: 11.5px;
      line-height: 1.45;
      font-style: normal;
      color: var(--u-text-3);
    }
  }

  &__ro-tag {
    display: inline-block;
    padding: 0 7px;
    border: 1px solid #d6dde8;
    border-radius: 99px;
    font-size: 10.5px;
    line-height: 18px;
    color: #475569;
    background: #f1f5f9;
  }

  &__restored-tag {
    display: inline-block;
    padding: 0 7px;
    border: 1px solid #a9e7bd;
    border-radius: 99px;
    font-size: 10.5px;
    line-height: 18px;
    color: #15803d;
    background: #e9fbef;
  }

  &__err {
    font-size: 12px;
    line-height: 1.4;
    color: #be123c;
    overflow-wrap: anywhere;
  }

  &__val {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 4px;
    max-width: 150px;
    padding: 5px 8px;
    border: 1px solid var(--u-border);
    border-radius: 8px;
    font: inherit;
    font-size: 12.5px;
    color: var(--u-text-2);
    background: #fff;
    cursor: pointer;

    &:disabled {
      border-color: transparent;
      background: none;
      cursor: default;
    }
  }

  &__val-text {
    overflow: hidden;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__bar {
    position: sticky;
    bottom: 0;
    z-index: 4;
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    margin-top: 10px;
    padding: 10px 16px calc(10px + env(safe-area-inset-bottom));
    border-top: 1px solid #eef0f8;
    background: rgb(255 255 255 / 95%);
    backdrop-filter: blur(14px);

    &--dirty {
      box-shadow: 0 -6px 18px -14px rgb(76 81 191 / 60%);
    }
  }

  &__bar-text {
    font-size: 12.5px;
    color: var(--u-text-2);
  }

  &__bar-acts {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    gap: 8px;

    :deep(.van-button) {
      height: 40px;
      padding: 0 16px;
    }
  }

  &__bottom {
    height: 8px;
  }

  &__sheet-meta {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: start;
    gap: 2px;
    padding: 0 4px 10px;

    b {
      font-size: 14.5px;
      font-weight: 700;
    }

    code {
      font-size: 11.5px;
      color: var(--u-text-3);
      overflow-wrap: anywhere;
    }

    i {
      font-size: 12px;
      line-height: 1.5;
      font-style: normal;
      color: var(--u-text-3);
    }
  }

  &__mono-field {
    :deep(.van-field__control) {
      font-family: var(--u-font-mono);
      font-size: 12.5px;
    }
  }
}
</style>
