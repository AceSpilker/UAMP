<!-- 后台外壳（手机，Vant）：顶栏（菜单按钮、页面标题、通知、头像）+ 内容区，整屏固定，只有内容区滚动。
     导航、语言切换、待发布提醒、Nginx 状态与管理员操作都收在左侧弹出的导航弹层里（原型：顶栏只有菜单/标题/铃铛/头像）。 -->
<script setup lang="ts">
import {onMounted, onUnmounted, ref, useTemplateRef, watch} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {useI18n} from 'vue-i18n'
import {Locale as vantLocale} from 'vant'
import {useAdminAppStore} from '@/admin/stores/app'
import {useUserStore} from '@/admin/stores/user'
import {usePlatformStore} from '@/stores/platform'
import Brand from '@/components/common/Brand/Brand.vue'
import NginxStatusCard from '@/components/common/NginxStatusCard/NginxStatusCard.vue'
import PendingChangesPill from '@/components/common/PendingChangesPill/PendingChangesPill.vue'
import BackTopIcon from '@/components/common/BackTopIcon/BackTopIcon.vue'
import LangSwitch from '@/components/mobile/LangSwitch/LangSwitch.vue'
import SideMenu from '@/components/mobile/SideMenu/SideMenu.vue'
import NoticeBell from '@/components/mobile/NoticeBell/NoticeBell.vue'
import AdminActions from '@/admin/components/mobile/AdminActions/AdminActions.vue'
import {pressAsClick} from '@/utils/dom'

const route = useRoute()
const router = useRouter()
const {t, locale} = useI18n()
const user = useUserStore()
const app = useAdminAppStore()
const platform = usePlatformStore()
const navOpen = ref(false)
const main = useTemplateRef<HTMLElement>('main')

// Vant 自带的文案（取消、确定、加载中…）跟着界面语言走；Vant 内置 zh-CN 与 en-US
watch(locale, (v) => vantLocale.use(v === 'en-US' ? 'en-US' : 'zh-CN'), {immediate: true})

function go(path: string) {
  navOpen.value = false
  if (path !== route.path) void router.push(path)
}

onMounted(() => {
  void platform.load().catch(() => undefined)
  app.startPolling()
})
onUnmounted(() => app.stopPolling())
</script>

<template>
  <div class="mobile-layout">
    <van-nav-bar
      :title="t(route.meta.title)"
      :border="false"
      safe-area-inset-top
      class="mobile-layout__bar"
    >
      <template #left>
        <!-- 错误页没有导航意义：顶栏用返回箭头替代菜单按钮（原型图 15/16） -->
        <button
          v-if="route.meta.navBack"
          type="button"
          class="mobile-layout__btn"
          :aria-label="t('common.back')"
          @click="router.back()"
        >
          <van-icon name="arrow-left" />
        </button>
        <button
          v-else
          type="button"
          class="mobile-layout__btn"
          :aria-label="t('common.menu')"
          :aria-expanded="navOpen"
          @click="navOpen = true"
        >
          <van-icon name="wap-nav" />
        </button>
      </template>
      <template #right>
        <NoticeBell />
        <button
          type="button"
          class="mobile-layout__avatar"
          :aria-label="t('common.adminMenu')"
          :aria-expanded="navOpen"
          @click="navOpen = true"
        >
          {{ user.initial }}
        </button>
      </template>
    </van-nav-bar>

    <!-- 外层只负责定位，内层负责滚动：回到顶部按钮挂在外层 -->
    <div class="mobile-layout__body">
      <main ref="main" class="mobile-layout__main"><RouterView /></main>
      <van-back-top
        :target="main"
        :teleport="null"
        :offset="200"
        :right="14"
        :bottom="16"
        :aria-label="t('common.backToTop')"
        role="button"
        tabindex="0"
        @keydown.enter.space.prevent="pressAsClick"
      >
        <BackTopIcon />
      </van-back-top>
    </div>

    <!-- 导航弹层：品牌、语言切换、待发布提醒、菜单、管理员操作与 Nginx 状态。就渲染在外壳里，不传送到 body -->
    <van-popup
      :show="navOpen"
      position="left"
      :teleport="null"
      class="mobile-layout__nav"
      :style="{width: '82%', height: '100%'}"
      @update:show="navOpen = $event"
    >
      <div class="mobile-layout__nav-inner">
        <div class="mobile-layout__nav-top">
          <Brand />
          <button
            type="button"
            class="mobile-layout__btn"
            :aria-label="t('common.nav.close')"
            @click="navOpen = false"
          >
            <van-icon name="cross" />
          </button>
        </div>
        <div class="mobile-layout__nav-tools">
          <LangSwitch />
          <PendingChangesPill @select="navOpen = false" />
        </div>
        <div class="mobile-layout__nav-menu">
          <SideMenu @select="go" />
        </div>
        <div class="mobile-layout__nav-foot">
          <AdminActions />
          <NginxStatusCard />
        </div>
      </div>
    </van-popup>
  </div>
</template>

<style scoped lang="scss">
@use '../../styles/back-top' as *;

.mobile-layout {
  display: grid;
  grid-template-rows: auto minmax(0, 1fr); // 顶栏 + 内容区，整体固定为一屏
  height: 100dvh;
  min-height: 0;

  &__bar {
    background: rgb(255 255 255 / 90%);

    :deep(.van-nav-bar__title) {
      max-width: 50%; // 右侧按钮随语言变长，标题最宽一半，避免重叠
      overflow: hidden;
      font-weight: 800;
      white-space: nowrap;
      text-overflow: ellipsis;
    }

    :deep(.van-nav-bar__right) {
      display: grid;
      grid-auto-flow: column;
      grid-auto-columns: max-content;
      align-items: center;
      gap: 10px;
      padding-right: 12px;
    }

    :deep(.van-nav-bar__left) {
      display: grid;
      align-items: center;
      padding-left: 12px;
    }
  }

  &__btn,
  &__avatar {
    display: grid;
    place-items: center;
    width: 40px; // 触控目标不小于 40px
    height: 40px;
    padding: 0;
    border: 0;
    font: inherit;
    cursor: pointer;

    &:focus-visible {
      outline: 2px solid var(--u-primary);
      outline-offset: 2px;
    }
  }

  &__btn {
    border-radius: 12px;
    font-size: 20px;
    color: var(--u-text-1);
    background: rgb(99 102 241 / 10%);
  }

  &__avatar {
    border-radius: 50%;
    font-size: 14px;
    font-weight: 700;
    color: #fff;
    background: linear-gradient(135deg, #5b6cff, #a855f7);
    box-shadow: 0 6px 14px -8px rgb(91 108 255 / 90%);
  }

  // 内容区：整屏固定，只有这里滚动
  &__body {
    position: relative; // 回到顶部按钮（绝对定位）的参照
    display: grid;
    grid-template-rows: minmax(0, 1fr);
    min-height: 0;
  }

  &__main {
    min-height: 0;
    padding-bottom: env(safe-area-inset-bottom);
    overflow: auto;
    overscroll-behavior: contain;
  }

  :deep(.van-back-top) {
    @include back-top; // 两端同一种按钮（见"回到顶部"）；绝对定位，相对内容区
  }

  &__nav {
    overflow: hidden;
  }

  &__nav-inner {
    display: grid;
    grid-template-rows:
      auto auto minmax(0, 1fr)
      auto; // 品牌与关闭 | 语言切换与待发布提醒 | 可滚动的菜单 | 管理员操作与 Nginx 状态

    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
    height: 100%;
    padding: calc(18px + env(safe-area-inset-top)) 12px calc(14px + env(safe-area-inset-bottom));
    background: rgb(255 255 255 / 96%);
  }

  &__nav-top {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    padding: 2px 4px;

    :deep(.brand) {
      padding-bottom: 0;
    }
  }

  &__nav-tools {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    justify-items: start;
    gap: 8px;
    padding: 0 6px;
  }

  &__nav-menu {
    min-height: 0;
    overflow: auto;
    overscroll-behavior: contain;
  }

  &__nav-foot {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
    padding-top: 12px;
    border-top: 1px solid #eef0f8;
  }
}
</style>
