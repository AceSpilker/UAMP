<!-- 应用菜单管理（手机，Vant）：按分组的列表，应用行右滑可上移 / 下移 / 移动到其他分组，
     开关在每一行右侧；底部是固定的保存条（避开 Home 条）。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import {useViewProps} from '@/composables/useViewProps'
import type {AppMenuPageState} from './useAppMenu'
import type {MenuApp} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AppMenuPageState>()
const {t} = useI18n()
const state = useViewProps(props)

/* ---------- 移动到分组（van-picker） ---------- */
const moveTarget = ref<MenuApp | null>(null)
const moveOpen = computed({
  get: () => moveTarget.value !== null,
  set: (value: boolean) => {
    if (!value) moveTarget.value = null
  },
})
const moveColumns = computed(() =>
  state.groupMoveOptions.map((o) => ({text: o.label, value: o.value})),
)

function openMove(app: MenuApp) {
  moveTarget.value = app
}

function onMoveConfirm(options: {
  selectedOptions: Array<{text?: string; value?: number | string}>
}) {
  const app = moveTarget.value
  const first = options.selectedOptions?.[0]
  moveTarget.value = null
  if (!app || typeof first?.value !== 'number') return
  state.moveToGroup(app, first.value)
}
</script>

<template>
  <div class="mmenu">
    <van-notice-bar
      left-icon="info-o"
      :text="state.dirty ? t('app.menu.unsaved') : t('app.menu.mobileHint')"
      class="mmenu__notice"
    />

    <!-- 请求失败：提示 + 重试 -->
    <div v-if="state.error" class="mmenu__error" role="alert">
      <van-icon name="warning-o" aria-hidden="true" />
      <span class="mmenu__error-text">{{ state.error }}</span>
      <van-button size="small" type="primary" plain @click="state.reload()">{{
        t('common.retry')
      }}</van-button>
    </div>

    <van-skeleton v-else-if="state.loading" :row="8" class="mmenu__skeleton" />

    <template v-else>
      <van-cell-group
        v-for="(g, gi) in state.groups"
        :key="g.id ?? 'ungrouped'"
        inset
        class="mmenu__group"
      >
        <template #title>
          <div class="mmenu__group-head">
            <van-button
              size="mini"
              plain
              icon="arrow-up"
              :disabled="gi === 0 || gi > state.lastRealIndex"
              @click="state.moveGroup(gi, -1)"
            />
            <van-button
              size="mini"
              plain
              icon="arrow-down"
              :disabled="gi >= state.lastRealIndex"
              @click="state.moveGroup(gi, 1)"
            />
            <AppIcon :icon="g.icon" :name="g.name" size="xs" />
            <b class="mmenu__group-name">{{ g.name }}</b>
            <i class="mmenu__group-count">{{ t('common.count.apps', {n: g.apps.length}) }}</i>
          </div>
        </template>

        <van-swipe-cell v-for="(a, ai) in g.apps" :key="a.id">
          <div class="mmenu__row">
            <AppIcon :icon="a.icon" :name="a.name" size="sm" />
            <span class="mmenu__row-text">
              <b>{{ a.name }}</b>
              <i class="u-mono">{{ a.code }}</i>
            </span>
            <van-switch
              v-model="a.show_in_portal"
              size="22px"
              :aria-label="t('app.menu.showInPortal')"
            />
          </div>
          <template #right>
            <van-button
              square
              type="primary"
              plain
              icon="arrow-up"
              class="mmenu__swipe-btn"
              :disabled="ai === 0"
              @click="state.moveApp(gi, ai, -1)"
            />
            <van-button
              square
              type="primary"
              plain
              icon="arrow-down"
              class="mmenu__swipe-btn"
              :disabled="ai === g.apps.length - 1"
              @click="state.moveApp(gi, ai, 1)"
            />
            <van-button
              square
              type="primary"
              plain
              icon="exchange"
              class="mmenu__swipe-btn"
              @click="openMove(a)"
            />
          </template>
        </van-swipe-cell>

        <p v-if="g.apps.length === 0" class="mmenu__group-empty">{{ t('app.menu.emptyGroup') }}</p>
      </van-cell-group>

      <p class="mmenu__tip">
        <van-icon name="info-o" aria-hidden="true" />
        <span>{{ t('app.menu.mobileHint') }}</span>
      </p>
    </template>

    <!-- 固定的保存条：撤销 + 保存 -->
    <div class="mmenu__bar" :class="{'mmenu__bar--on': state.dirty}">
      <van-button plain type="primary" :disabled="!state.dirty" @click="state.revert()">
        {{ t('app.menu.revert') }}
      </van-button>
      <van-button
        v-if="state.canSave"
        type="primary"
        :loading="state.saving"
        :disabled="!state.dirty"
        @click="state.save()"
      >
        {{ t('common.save') }}
      </van-button>
    </div>

    <!-- 移动到分组 -->
    <van-popup :show="moveOpen" position="bottom" round @update:show="moveOpen = $event">
      <van-picker
        :columns="moveColumns"
        :title="t('app.menu.moveTo')"
        :confirm-button-text="t('common.confirm')"
        :cancel-button-text="t('common.cancel')"
        @confirm="onMoveConfirm"
        @cancel="moveTarget = null"
      />
    </van-popup>
  </div>
</template>

<style scoped lang="scss">
.mmenu {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start;
  gap: 10px;
  padding-bottom: 4px;

  &__notice {
    border-radius: 12px;
  }

  &__error {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr) max-content;
    align-items: center;
    gap: 8px;
    margin: 0 16px;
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
    margin: 8px 16px;
  }

  &__group {
    overflow: hidden;
  }

  &__group-head {
    display: grid;
    grid-template-columns: max-content max-content auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 6px;

    :deep(.van-button) {
      height: 28px;
      padding: 0 10px;
    }
  }

  &__group-name {
    overflow: hidden;
    font-size: 14px;
    font-weight: 700;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__group-count {
    font-size: 12px;
    font-style: normal;
    font-weight: 400;
    color: var(--u-text-3);
  }

  &__group-empty {
    margin: 0;
    padding: 10px 16px;
    font-size: 12.5px;
    color: var(--u-text-3);
  }

  &__row {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    min-height: 52px;
    padding: 0 14px 0 16px;
    background: #fff;
  }

  &__row-text {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    min-width: 0;

    b {
      overflow: hidden;
      font-size: 14.5px;
      font-weight: 650;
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

  &__swipe-btn {
    height: 100%;
  }

  &__tip {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: start;
    gap: 6px;
    margin: 4px 16px 0;
    padding: 9px 12px;
    border: 1px dashed #d6dbf3;
    border-radius: 12px;
    font-size: 12.5px;
    line-height: 1.5;
    color: var(--u-text-2);
    background: rgb(255 255 255 / 82%);
  }

  // 固定的保存条：贴底、避开 Home 条
  &__bar {
    position: sticky;
    bottom: 0;
    z-index: 5;
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: minmax(0, 1fr);
    gap: 10px;
    margin-top: 4px;
    padding: 10px 14px calc(10px + env(safe-area-inset-bottom));
    border-top: 1px solid #eef0f8;
    background: rgb(255 255 255 / 95%);

    :deep(.van-button) {
      height: 44px;
    }

    &--on {
      box-shadow: 0 -8px 24px -18px rgb(76 81 191 / 60%);
    }
  }
}
</style>
