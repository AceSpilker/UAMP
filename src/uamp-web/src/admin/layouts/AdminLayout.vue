<!-- 后台外壳（PC 与平板，Element Plus）：左侧导航 + 顶栏 + 内容区，固定一屏，内容区自己滚动。
     窗口再矮也是如此：外壳高度是 100dvh，内容区是 Grid 的 minmax(0, 1fr) 行并写了 min-height: 0。 -->
<script setup lang="ts">
import {computed, onMounted, onUnmounted} from 'vue'
import {useRoute} from 'vue-router'
import {useI18n} from 'vue-i18n'
import {useResponsive} from '@/composables/useResponsive'
import {elementLocale} from '@/ui/elementLocale'
import {useAdminAppStore} from '@/admin/stores/app'
import {usePlatformStore} from '@/stores/platform'
import {ADMIN_HOME} from '@/router/routes'
import Brand from '@/components/common/Brand/Brand.vue'
import NginxStatusCard from '@/components/common/NginxStatusCard/NginxStatusCard.vue'
import PendingChangesPill from '@/components/common/PendingChangesPill/PendingChangesPill.vue'
import BackTopIcon from '@/components/common/BackTopIcon/BackTopIcon.vue'
import LangSwitch from '@/components/pc/LangSwitch/LangSwitch.vue'
import SideMenu from '@/components/pc/SideMenu/SideMenu.vue'
import NoticeBell from '@/components/pc/NoticeBell/NoticeBell.vue'
import AdminDropdown from '@/admin/components/pc/AdminDropdown/AdminDropdown.vue'
import {pressAsClick} from '@/utils/dom'

const route = useRoute()
const {t} = useI18n()
const {isCompact} = useResponsive()
const app = useAdminAppStore()
const platform = usePlatformStore()

const pageTitle = computed(() => t(route.meta.title))
const isDashboard = computed(() => route.path === ADMIN_HOME)

// 外壳挂载期间轮询 Nginx 状态与工作台概览（通知铃铛、待发布提醒用）；平台信息启动时没取到的话再试一次
onMounted(() => {
  void platform.load().catch(() => undefined)
  app.startPolling()
})
// 外壳卸载（退出登录、窗口跨过断点换成手机外壳）时停止轮询
onUnmounted(() => app.stopPolling())
</script>

<template>
  <el-config-provider :locale="elementLocale">
    <div class="admin-layout" :class="{'admin-layout--compact': isCompact}">
      <aside class="admin-layout__side">
        <Brand :compact="isCompact" />
        <SideMenu :collapsed="isCompact" />
        <!-- 平板与小窗口：导航收成一列图标，状态卡放不下，不显示 -->
        <NginxStatusCard v-if="!isCompact" />
      </aside>

      <header class="admin-layout__head">
        <el-breadcrumb class="admin-layout__crumbs" separator="/">
          <el-breadcrumb-item :to="{path: ADMIN_HOME}">{{
            t('menu.group.dashboard')
          }}</el-breadcrumb-item>
          <el-breadcrumb-item v-if="!isDashboard">{{ pageTitle }}</el-breadcrumb-item>
        </el-breadcrumb>
        <div class="admin-layout__actions">
          <LangSwitch />
          <PendingChangesPill v-if="!isCompact" />
          <NoticeBell />
          <AdminDropdown />
        </div>
      </header>

      <!-- 外层只负责定位，内层负责滚动：回到顶部按钮挂在外层，不会跟着内容滚走 -->
      <div class="admin-layout__main">
        <main id="admin-main" class="admin-layout__scroll"><RouterView /></main>
        <el-backtop
          target="#admin-main"
          :visibility-height="120"
          :right="24"
          :bottom="24"
          :aria-label="t('common.backToTop')"
          role="button"
          tabindex="0"
          @keydown.enter.space.prevent="pressAsClick"
        >
          <BackTopIcon />
        </el-backtop>
      </div>
    </div>
  </el-config-provider>
</template>

<style scoped lang="scss">
@use '../../styles/back-top' as *;

.admin-layout {
  display: grid;
  grid-template-areas:
    'side head'
    'side main'; // 左边导航，右边上下两行

  grid-template-columns: auto minmax(0, 1fr);
  grid-template-rows: auto minmax(0, 1fr);
  height: 100dvh; // 整个外壳固定为一屏：导航与顶栏不动，只有内容区滚动
  min-height: 0;
  background-image: var(--u-aurora);

  &--compact {
    --side-width: 68px; // 平板与小窗口：导航收成一列图标
  }
}

.admin-layout__side {
  display: grid;
  grid-area: side;
  grid-template-rows: auto minmax(0, 1fr) auto;
  width: var(--side-width, 200px);
  padding: 14px 12px;
  background: linear-gradient(180deg, rgb(255 255 255 / 90%), rgb(255 255 255 / 68%));
  backdrop-filter: blur(18px) saturate(150%);
  border-right: 1px solid rgb(99 102 241 / 10%);
  box-shadow: 8px 0 24px -18px rgb(31 36 55 / 25%);
  transition: width 0.2s;
}

.admin-layout__head {
  display: grid;
  grid-area: head;
  grid-template-columns: minmax(0, 1fr) auto; // 面包屑 | 操作区
  align-items: center;
  gap: 12px;
  height: 54px;
  padding: 0 18px;
  background: rgb(255 255 255 / 80%);
  backdrop-filter: blur(16px) saturate(150%);
  border-bottom: 1px solid rgb(99 102 241 / 10%);
}

.admin-layout__crumbs {
  min-width: 0;
  font-size: 13px;

  :deep(.el-breadcrumb__inner),
  :deep(.el-breadcrumb__inner a) {
    color: var(--u-text-3);
    font-weight: 500;
  }

  :deep(.el-breadcrumb__item:last-child .el-breadcrumb__inner) {
    color: var(--u-text-1);
    font-weight: 700;
  }
}

.admin-layout__actions {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 14px;
}

.admin-layout__main {
  position: relative; // 回到顶部按钮（绝对定位）的参照
  grid-area: main;
  display: grid;
  grid-template-rows: minmax(0, 1fr);
  min-width: 0;
  min-height: 0;
}

.admin-layout__scroll {
  min-width: 0;
  min-height: 0;
  padding: 16px 24px 20px; // 左右 24px：列表与卡片不贴着内容区的边
  overflow: auto;
  overscroll-behavior: contain;
}

.admin-layout__main :deep(.el-backtop) {
  @include back-top; // 两端同一种按钮（见"回到顶部"）；绝对定位，相对内容区

  --el-backtop-bg-color: transparent; // Element Plus 默认的底色与悬停底色不要，只留渐变
  --el-backtop-hover-bg-color: transparent;
}
</style>
