<!-- 授权权限分配（手机，Vant）：视角切换是顶部的下拉；当前对象一行（点击弹出可搜索的切换列表），
     勾选列表在下面滚动；底部是固定的"保存"栏（避开 Home 条）。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import type {AuthAssignPageState} from './useAuthAssign'
import type {Application, AuthCode} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AuthAssignPageState>()
const {t} = useI18n()
const state = useViewProps(props)

const modeOptions = computed(() => [
  {text: t('auth.assign.byCode'), value: 'code'},
  {text: t('auth.assign.byApp'), value: 'app'},
])

/* ---------- 切换当前对象（可搜索的底部弹层） ---------- */

const pickOpen = ref(false)

const pickTitle = computed(() =>
  state.mode === 'code' ? t('auth.assign.pickCode') : t('auth.assign.pickApp'),
)
const pickPlaceholder = computed(() =>
  state.mode === 'code' ? t('auth.assign.searchCode') : t('auth.assign.searchApp'),
)
const pickCodes = computed(() => {
  const word = pickKeyword.value.trim().toLowerCase()
  if (!word) return state.codes
  return state.codes.filter(
    (c) => c.name.toLowerCase().includes(word) || c.code_hint.toLowerCase().includes(word),
  )
})
const pickApps = computed(() => {
  const word = pickKeyword.value.trim().toLowerCase()
  if (!word) return state.apps
  return state.apps.filter(
    (a) => a.name.toLowerCase().includes(word) || a.code.toLowerCase().includes(word),
  )
})

const pickKeyword = ref('')

function onPickCode(row: AuthCode) {
  pickOpen.value = false
  pickKeyword.value = ''
  void state.selectCode(row.id)
}

function onPickApp(row: Application) {
  pickOpen.value = false
  pickKeyword.value = ''
  void state.selectApp(row.id)
}

function codeStatusProps(row: AuthCode) {
  return statusProps('code', row.status)
}

function onModeChange(value: string | number | boolean | object) {
  void state.setMode(value === 'app' ? 'app' : 'code')
}
</script>

<template>
  <div class="massign">
    <!-- 顶部：视角切换 + 当前对象 -->
    <div class="massign__top">
      <van-dropdown-menu>
        <van-dropdown-item
          :model-value="state.mode"
          :options="modeOptions"
          @change="onModeChange"
        />
      </van-dropdown-menu>
      <van-cell
        :title="state.currentName || t('auth.assign.pickFirst')"
        :label="state.currentSub"
        center
        is-link
        @click="pickOpen = true"
      >
        <template #value>
          <span class="massign__switch">{{ t('auth.assign.switch') }}</span>
        </template>
      </van-cell>
    </div>

    <!-- 勾选区：在页面内容区里滚动 -->
    <div class="massign__body">
      <p class="massign__count">{{ t('common.count.selected', {n: state.checkedCount}) }}</p>

      <div v-if="state.listError" class="massign__error" role="alert">
        <span>{{ state.listError }}</span>
        <van-button size="small" plain type="primary" @click="state.reloadList()">
          {{ t('common.retry') }}
        </van-button>
      </div>

      <template v-else-if="state.mode === 'code'">
        <div v-if="!state.currentCodeId" class="massign__tip">
          <van-icon name="info-o" aria-hidden="true" />
          <span>{{ t('auth.assign.pickFirst') }}</span>
        </div>
        <div v-else-if="state.rightLoading" class="massign__loading">{{ t('common.loading') }}</div>
        <div v-else-if="state.rightError" class="massign__error" role="alert">
          <span>{{ state.rightError }}</span>
          <van-button size="small" plain @click="state.reloadRight()">{{
            t('common.retry')
          }}</van-button>
        </div>
        <template v-else>
          <section
            v-for="group in state.treeGroups"
            :key="group.id ?? 'ungrouped'"
            class="massign__group"
          >
            <p class="massign__group-head">
              <span class="massign__group-name">{{ group.name }}</span>
              <van-checkbox
                :model-value="state.isGroupAll(group)"
                :indeterminate="state.isGroupSome(group) && !state.isGroupAll(group)"
                :disabled="group.apps.every((a) => a.disabled)"
                @update:model-value="state.toggleGroup(group, $event)"
              />
            </p>
            <div class="massign__rows">
              <label
                v-for="app in group.apps"
                :key="app.id"
                class="massign__row"
                :class="{'massign__row--off': app.disabled}"
              >
                <span class="massign__row-text">
                  <b>{{ app.name }}</b>
                </span>
                <van-checkbox
                  :model-value="state.isAppChecked(app.id)"
                  :disabled="app.disabled"
                  @update:model-value="state.toggleApp(app.id, $event)"
                />
              </label>
            </div>
          </section>
        </template>
      </template>

      <template v-else>
        <div v-if="!state.currentAppId" class="massign__tip">
          <van-icon name="info-o" aria-hidden="true" />
          <span>{{ t('auth.assign.pickFirst') }}</span>
        </div>
        <div v-else-if="state.rightLoading" class="massign__loading">{{ t('common.loading') }}</div>
        <div v-else-if="state.rightError" class="massign__error" role="alert">
          <span>{{ state.rightError }}</span>
          <van-button size="small" plain @click="state.reloadRight()">{{
            t('common.retry')
          }}</van-button>
        </div>
        <template v-else>
          <div class="massign__rows">
            <label
              v-for="row in state.codes"
              :key="row.id"
              class="massign__row assign__codemix"
              :class="{'massign__row--on': state.isCodeChecked(row.id)}"
            >
              <span class="massign__row-text">
                <b>{{ row.name }}</b>
                <i class="u-mono">{{ row.code_hint }}</i>
              </span>
              <span class="massign__row-side">
                <StatusTag v-bind="codeStatusProps(row)" />
                <van-checkbox
                  :model-value="state.isCodeChecked(row.id)"
                  @update:model-value="state.toggleCode(row.id)"
                />
              </span>
            </label>
          </div>
        </template>
      </template>
      <div class="massign__bottom" />
    </div>

    <!-- 底部固定的保存栏 -->
    <div class="massign__foot">
      <span class="massign__impact">
        <van-icon name="warning-o" aria-hidden="true" />
        {{ state.impactText }}
      </span>
      <van-button
        type="primary"
        block
        round
        :loading="state.saving"
        :disabled="!state.canAssign"
        @click="state.save()"
      >
        {{ t('auth.assign.save') }}
      </van-button>
    </div>

    <!-- 切换当前对象 -->
    <van-popup
      :show="pickOpen"
      position="bottom"
      round
      :style="{height: '72%'}"
      @update:show="pickOpen = $event"
    >
      <div class="massign__pick">
        <p class="massign__pick-title" role="heading" aria-level="2">{{ pickTitle }}</p>
        <van-search v-model="pickKeyword" shape="round" :placeholder="pickPlaceholder" />
        <div class="massign__pick-list">
          <template v-if="state.mode === 'code'">
            <van-cell
              v-for="row in pickCodes"
              :key="row.id"
              :title="row.name"
              :label="row.code_hint"
              clickable
              @click="onPickCode(row)"
            >
              <template #value>
                <StatusTag v-bind="codeStatusProps(row)" />
              </template>
            </van-cell>
          </template>
          <template v-else>
            <van-cell
              v-for="row in pickApps"
              :key="row.id"
              :title="row.name"
              :label="row.access_path ?? row.code"
              clickable
              @click="onPickApp(row)"
            >
              <template #icon>
                <AppIcon :icon="row.icon" :name="row.name" size="sm" class="massign__pick-ico" />
              </template>
            </van-cell>
          </template>
          <van-empty
            v-if="state.mode === 'code' && pickCodes.length === 0"
            :description="t('auth.assign.noCodes')"
          />
          <van-empty
            v-if="state.mode === 'app' && pickApps.length === 0"
            :description="t('auth.assign.noApps')"
          />
        </div>
      </div>
    </van-popup>
  </div>
</template>

<style scoped lang="scss">
.massign {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr) auto;
  gap: 6px;
  height: 100%;
  min-height: 0;

  &__top {
    border-bottom: 1px solid #eef0f8;
    background: rgb(255 255 255 / 96%);
  }

  &__switch {
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__body {
    min-height: 0;
    padding: 0 16px calc(12px + env(safe-area-inset-bottom));
    overflow: auto;
    overscroll-behavior: contain;
  }

  &__count {
    margin: 6px 0 8px;
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__tip {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: start;
    gap: 6px;
    margin-top: 8px;
    padding: 9px 12px;
    border: 1px dashed #d6dbf3;
    border-radius: 12px;
    font-size: 12.5px;
    line-height: 1.5;
    color: var(--u-text-2);
    background: rgb(255 255 255 / 82%);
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
    gap: 8px;
    margin-top: 8px;
    padding: 10px 12px;
    border-radius: 12px;
    font-size: 13px;
    color: #be123c;
    background: #ffe9ec;
  }

  &__group {
    margin-top: 8px;
    overflow: hidden;
    border: 1px solid #e7e9f6;
    border-radius: 14px;
    background: rgb(255 255 255 / 93%);
  }

  &__group-head {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    margin: 0;
    padding: 10px 14px 8px;
    font-size: 13px;
    font-weight: 700;
    color: var(--u-text-3);
  }

  &__group-name {
    overflow: hidden;
    font-weight: 700;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__rows {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
  }

  &__row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    min-height: 48px;
    padding: 6px 14px;
    border-top: 1px solid #f1f2f8;
    cursor: pointer;

    &:first-child {
      border-top: 0;
    }

    &--off .massign__row-text b {
      color: #a3acb9;
    }

    &--on {
      background: #f6f7ff;
    }
  }

  &__row-text {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 14.5px;
      font-weight: 600;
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

  &__row-side {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 10px;
  }

  &__bottom {
    height: 4px;
  }

  &__foot {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
    padding: 10px 16px calc(12px + env(safe-area-inset-bottom));
    border-top: 1px solid #eef0f8;
    background: rgb(255 255 255 / 95%);

    :deep(.van-button) {
      height: 44px;
    }
  }

  &__impact {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    justify-content: center;
    gap: 5px;
    font-size: 12.5px;
    color: #b45309;
  }

  &__pick {
    display: grid;
    grid-template-rows: auto auto minmax(0, 1fr);
    gap: 4px;
    height: 100%;
    overflow: hidden;
  }

  &__pick-title {
    margin: 0;
    padding: 16px 44px 6px;
    font-size: 16px;
    font-weight: 800;
    text-align: center;
  }

  &__pick-list {
    min-height: 0;
    padding: 0 4px calc(12px + env(safe-area-inset-bottom));
    overflow: auto;
    overscroll-behavior: contain;
  }

  &__pick-ico {
    margin-right: 8px;
  }
}
</style>
