<!-- 门户外壳（PC 与平板，Element Plus）：顶栏 + 内容区 + 页脚，整体固定一屏，只有内容区滚动。
     顶栏右侧：语言切换、会话剩余时间、当前授权码、"会话信息"（抽屉）、"退出登录"（需二次确认）、"管理后台"（新标签页）。 -->
<script setup lang="ts">
import {computed, onMounted} from 'vue'
import {useRouter} from 'vue-router'
import {useI18n} from 'vue-i18n'
import {Clock} from '@element-plus/icons-vue'
import Brand from '@/components/common/Brand/Brand.vue'
import SiteFooter from '@/components/common/SiteFooter/SiteFooter.vue'
import BackTopIcon from '@/components/common/BackTopIcon/BackTopIcon.vue'
import LangSwitch from '@/components/pc/LangSwitch/LangSwitch.vue'
import SessionPanel from '@/portal/components/SessionPanel/Pc.vue'
import SessionExpiryAlert from '@/portal/components/SessionExpiryAlert/Pc.vue'
import {useSessionExpiry} from '@/portal/components/SessionExpiryAlert/SessionExpiryAlert'
import {useSession} from '@/portal/composables/useSession'
import {useSessionPanel} from '@/portal/components/SessionPanel/SessionPanel'
import {usePlatformStore} from '@/stores/platform'
import {ADMIN_LOGIN} from '@/router/routes'
import {pressAsClick} from '@/utils/dom'

const {t} = useI18n()
const router = useRouter()
const platform = usePlatformStore()
const {store, remainingText, logout} = useSession()
const panel = useSessionPanel()
const expiry = useSessionExpiry()

// 门户进入后台的快捷入口：在新标签页打开登录页。后台已有登录状态时守卫直接放进工作台
const adminHref = computed(() => router.resolve({path: ADMIN_LOGIN}).href)

onMounted(() => {
  void platform.load().catch(() => undefined)
})
</script>

<template>
  <div class="portal-layout">
    <header class="portal-layout__top">
      <Brand class="portal-layout__brand" :sub="t('brand.portal')" />
      <div class="portal-layout__actions">
        <LangSwitch />
        <span
          class="portal-layout__chip"
          :class="{'portal-layout__chip--warn': store.expiringSoon}"
        >
          <el-icon aria-hidden="true"><Clock /></el-icon>
          <span>{{ t('portal.session.remainingShort', {time: remainingText}) }}</span>
        </span>
        <span class="portal-layout__avatar" aria-hidden="true">{{ store.initial }}</span>
        <span class="portal-layout__user" :title="store.name">{{ store.name }}</span>
        <el-button @click="panel.show()">{{ t('portal.session.open') }}</el-button>
        <el-button @click="logout()">{{ t('common.logout') }}</el-button>
        <el-button tag="a" :href="adminHref" target="_blank" rel="noopener" type="primary" plain>
          {{ t('brand.adminEntry') }}
        </el-button>
      </div>
    </header>

    <!-- 会话剩余不足 5 分钟时的提醒条 -->
    <SessionExpiryAlert v-bind="expiry" />

    <!-- 外层只负责定位，内层负责滚动：回到顶部按钮挂在外层 -->
    <div class="portal-layout__body">
      <main id="portal-main" class="portal-layout__main"><RouterView /></main>
      <el-backtop
        target="#portal-main"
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

    <SiteFooter />
    <SessionPanel v-bind="panel" />
  </div>
</template>

<style scoped lang="scss">
@use '../../styles/breakpoints' as *;
@use '../../styles/back-top' as *;

.portal-layout {
  display: grid;
  grid-template-rows: auto auto minmax(0, 1fr) auto; // 顶栏、提醒条、内容（撑满剩余高度）、页脚
  grid-template-columns: minmax(0, 1fr);
  height: 100dvh;
  min-height: 0;
  overflow: hidden; // 外壳只定不滚：内容区才有滚动条（体验问题 2）
  background-image: var(--u-aurora);

  // 提醒条不是常驻的（剩余不足 5 分钟才出现）：它隐藏时不占格，页脚会顺延到
  // minmax(0,1fr) 行、被压成 0 高并溢出到外壳外——正是“页脚占空间/双滚动条”的根因。
  // 所以四个孩子都按行号就位，缺谁都不错位（体验问题 1）。
  &__top {
    grid-row: 1;
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: 12px;
    height: 58px;
    padding: 0 20px;
    background: rgb(255 255 255 / 82%);
    backdrop-filter: blur(16px) saturate(150%);
    border-bottom: 1px solid rgb(99 102 241 / 10%);
  }

  &__brand {
    padding: 0;
  }

  &__actions {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    justify-content: end;
    gap: 10px;

    :deep(.el-button + .el-button) {
      margin-left: 0;
    }
  }

  &__chip {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    justify-content: start;
    gap: 5px;
    padding: 3px 10px;
    border: 1px solid #fbd38d;
    border-radius: 99px;
    font-size: 12.5px;
    font-weight: 600;
    white-space: nowrap;
    color: #b45309;
    background: linear-gradient(135deg, #fff8e1, #ffe9b8);

    &--warn {
      color: #be123c;
      border-color: #fcb9c4;
      background: #ffe4e8;
    }
  }

  &__avatar {
    display: inline-grid;
    place-content: center;
    width: 28px;
    height: 28px;
    border-radius: 50%;
    font-size: 13px;
    font-weight: 800;
    color: #fff;
    background: linear-gradient(135deg, #22d3ee, #5b6cff 55%, #a855f7);
  }

  &__user {
    max-width: 160px;
    overflow: hidden;
    font-size: 13.5px;
    font-weight: 650;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  &__body {
    grid-row: 3;
    position: relative; // 回到顶部按钮（绝对定位）的参照
    display: grid;
    grid-template-rows: minmax(0, 1fr);
    min-height: 0;
  }

  &__main {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    min-height: 0;
    padding: 18px 24px 22px;
    overflow: auto;
    overscroll-behavior: contain;
  }

  // 提醒条与页脚也按行号就位（提醒条的根元素带本组件作用域，能被这里选中）
  > .session-expiry {
    grid-row: 2;
  }

  > .site-footer {
    grid-row: 4;
  }

  :deep(.el-backtop) {
    @include back-top; // 两端同一种按钮（见"回到顶部"）；绝对定位，相对内容区

    --el-backtop-bg-color: transparent;
    --el-backtop-hover-bg-color: transparent;
  }

  // 平板与小窗口：顶栏放不下这么多按钮，授权码名称隐藏，按钮只留文字
  @include tablet-down {
    &__top {
      padding: 0 14px;
    }

    &__user {
      display: none;
    }
  }
}
</style>
