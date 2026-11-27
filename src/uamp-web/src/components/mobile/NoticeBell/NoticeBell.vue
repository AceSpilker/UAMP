<!-- 通知入口（手机后台顶栏）：铃铛 + 角标，点开是从底部弹出的通知列表。点某一条进入对应的页面并收起弹层。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useRouter} from 'vue-router'
import {useI18n} from 'vue-i18n'
import {useAdminAppStore} from '@/admin/stores/app'

const {t} = useI18n()
const router = useRouter()
const app = useAdminAppStore()

const open = ref(false)
const items = computed(() =>
  app.notices.map((notice) => ({...notice, text: t(notice.key, notice.params ?? {})})),
)
const count = computed(() => items.value.length)

function go(to?: string) {
  open.value = false
  if (to) void router.push(to)
}
</script>

<template>
  <button
    type="button"
    class="notice-bell"
    :aria-label="t('common.notification')"
    @click="open = true"
  >
    <van-badge :show-zero="false" :content="count || ''" max="99">
      <van-icon class="notice-bell__icon" name="bell" />
    </van-badge>
  </button>
  <van-popup
    :show="open"
    position="bottom"
    round
    closeable
    class="notice-bell__popup"
    :style="{maxHeight: '80%'}"
    @update:show="open = $event"
  >
    <p class="notice-bell__title" role="heading" aria-level="2">{{ t('common.notification') }}</p>
    <div class="notice-bell__body">
      <van-cell-group inset>
        <van-cell v-if="count === 0" :title="t('component.notice.empty')" />
        <van-cell
          v-for="item in items"
          :key="item.id"
          clickable
          :is-link="!!item.to"
          @click="go(item.to)"
        >
          <template #title>
            <span class="notice-bell__row">
              <span
                class="notice-bell__dot"
                :class="`notice-bell__dot--${item.level}`"
                aria-hidden="true"
              ></span>
              <span class="notice-bell__text">{{ item.text }}</span>
            </span>
          </template>
        </van-cell>
      </van-cell-group>
    </div>
  </van-popup>
</template>

<style scoped lang="scss">
.notice-bell {
  display: grid;
  place-items: center;
  width: 40px;
  height: 40px;
  padding: 0;
  border: 0;
  color: var(--u-text-2);
  background: none;
  cursor: pointer;
}

.notice-bell__icon {
  font-size: 22px;
}

.notice-bell__popup {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr);
  overflow: hidden;

  :deep(.van-popup__close-icon) {
    color: var(--u-text-3);
  }
}

.notice-bell__title {
  margin: 0;
  padding: 18px 48px 6px;
  font-size: 16px;
  font-weight: 800;
  text-align: center;
}

.notice-bell__body {
  min-height: 0;
  padding-bottom: calc(16px + env(safe-area-inset-bottom));
  overflow: auto;
  overscroll-behavior: contain;
}

.notice-bell__row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: start;
  gap: 8px;
}

.notice-bell__dot {
  width: 8px;
  height: 8px;
  margin-top: 6px;
  border-radius: 50%;
  background: var(--u-info);

  &--error {
    background: var(--u-danger);
  }

  &--warning {
    background: var(--u-warning);
  }
}

.notice-bell__text {
  min-width: 0;
}
</style>
