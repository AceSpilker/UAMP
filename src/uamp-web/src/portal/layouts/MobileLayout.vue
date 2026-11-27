<!-- 门户外壳（手机，Vant）：导航栏（标题、"管理后台"入口、头像）+ 固定的搜索栏 + 滚动的内容区 + 两行的页脚。
     会话信息从底部弹出（点头像打开）。整屏固定，只有内容区滚动。 -->
<script setup lang="ts">
import {computed, onMounted, useTemplateRef} from 'vue'
import {useRouter} from 'vue-router'
import {useI18n} from 'vue-i18n'
import SiteFooter from '@/components/common/SiteFooter/SiteFooter.vue'
import BackTopIcon from '@/components/common/BackTopIcon/BackTopIcon.vue'
import SessionPanel from '@/portal/components/SessionPanel/Mobile.vue'
import SessionExpiryAlert from '@/portal/components/SessionExpiryAlert/Mobile.vue'
import {useSessionExpiry} from '@/portal/components/SessionExpiryAlert/SessionExpiryAlert'
import {useSession} from '@/portal/composables/useSession'
import {useSessionPanel} from '@/portal/components/SessionPanel/SessionPanel'
import {usePortalSearch} from '@/portal/composables/usePortalSearch'
import {usePlatformStore} from '@/stores/platform'
import {ADMIN_LOGIN} from '@/router/routes'
import {pressAsClick} from '@/utils/dom'

const {t} = useI18n()
const router = useRouter()
const platform = usePlatformStore()
const {store} = useSession()
const panel = useSessionPanel()
const expiry = useSessionExpiry()
const {keyword} = usePortalSearch()
const main = useTemplateRef<HTMLElement>('main')

const adminHref = computed(() => router.resolve({path: ADMIN_LOGIN}).href)

onMounted(() => {
  void platform.load().catch(() => undefined)
})
</script>

<template>
  <div class="portal-mobile">
    <van-nav-bar
      :title="t('brand.portal')"
      :border="false"
      safe-area-inset-top
      class="portal-mobile__bar"
    >
      <template #right>
        <!-- 在新标签页打开管理后台 -->
        <a class="portal-mobile__admin" :href="adminHref" target="_blank" rel="noopener">
          <van-icon name="manager-o" aria-hidden="true" />
          <span>{{ t('brand.adminEntry') }}</span>
        </a>
        <button
          type="button"
          class="portal-mobile__avatar"
          :aria-label="t('portal.session.open')"
          @click="panel.show()"
        >
          {{ store.initial }}
        </button>
      </template>
    </van-nav-bar>

    <!-- 搜索栏固定在导航栏下面，输入即过滤应用卡片，不随内容滚动 -->
    <div class="portal-mobile__search">
      <van-search
        v-model="keyword"
        shape="round"
        :placeholder="t('portal.home.searchPlaceholder')"
        :aria-label="t('common.search')"
        class="portal-mobile__search-field"
      />
    </div>

    <!-- 外层只负责定位，内层负责滚动：回到顶部按钮挂在外层 -->
    <div class="portal-mobile__body">
      <SessionExpiryAlert v-bind="expiry" />
      <main ref="main" class="portal-mobile__main"><RouterView /></main>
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

    <SiteFooter />
    <SessionPanel v-bind="panel" />
  </div>
</template>

<style scoped lang="scss">
@use '../../styles/back-top' as *;

.portal-mobile {
  display: grid;
  grid-template-rows: auto auto minmax(0, 1fr) auto; // 导航栏、搜索栏、内容（撑满剩余高度）、页脚
  grid-template-columns: minmax(0, 1fr);
  height: 100dvh;
  min-height: 0;
  background-image: var(--u-aurora);

  &__bar {
    background: rgb(255 255 255 / 90%);

    :deep(.van-nav-bar__title) {
      max-width: 50%; // 右侧入口随语言变长：标题最宽一半，避免重叠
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
  }

  &__admin {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 4px;
    min-height: 40px; // 触控目标不小于 40px
    padding: 5px 10px 5px 8px;
    border: 1px solid #c7d2fe;
    border-radius: 99px;
    font-size: 12.5px;
    font-weight: 700;
    color: var(--u-primary);
    text-decoration: none;
    background: #eff0ff;
  }

  &__avatar {
    display: grid;
    place-items: center;
    width: 40px;
    height: 40px;
    padding: 0;
    border: 0;
    border-radius: 50%;
    font: inherit;
    font-size: 14px;
    font-weight: 700;
    color: #fff;
    background: linear-gradient(135deg, #5b6cff, #a855f7);
    box-shadow: 0 6px 14px -8px rgb(91 108 255 / 90%);
    cursor: pointer;
  }

  // 检索区固定在上方
  &__search {
    position: relative;
    z-index: 5;
    border-bottom: 1px solid #eef0f8;
    background: #fff;
  }

  &__search-field {
    padding-top: 10px;
    padding-bottom: 6px;
    background: none;

    :deep(.van-search__field) {
      // 两端对齐的按钮与输入框之间留白
      padding-left: 0;
    }

    :deep(.van-search__content) {
      // 触控目标不小于 40px（Vant 默认 34px）
      min-height: 40px;
    }

    :deep(.van-field__control) {
      // 手机硬规则：输入框字号不小于 16px，iOS 聚焦才不会自动放大页面
      font-size: 16px;
    }
  }

  &__body {
    position: relative; // 回到顶部按钮（绝对定位）的参照
    display: grid;
    grid-template-rows: auto minmax(0, 1fr);
    min-height: 0;
  }

  &__main {
    min-height: 0;
    padding: 0 16px;
    overflow: auto;
    overscroll-behavior: contain;
  }

  :deep(.van-back-top) {
    @include back-top; // 两端同一种按钮（见"回到顶部"）；绝对定位，相对内容区
  }
}
</style>
