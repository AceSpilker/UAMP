<!-- 登录类页面（授权验证页、后台登录页）在手机上的外壳：品牌行 + 右上角语言切换 + 表单卡片 + 两行的备案页脚。
     只保留标题与表单，不显示卖点，把首屏留给表单。表单本体由各页面自己的 Mobile.vue 通过默认插槽放进来。 -->
<script setup lang="ts">
import SiteFooter from '@/components/common/SiteFooter/SiteFooter.vue'
import Brand from '@/components/common/Brand/Brand.vue'
import LangSwitch from '@/components/mobile/LangSwitch/LangSwitch.vue'

defineProps<{
  /** 品牌名称下面的一行小字（如门户验证页的"应用门户"）；不传时沿用品牌默认的副标签 */
  brandSub?: string | null
  /** 页脚版权后面是否带"仅限授权用户访问"（门户验证页） */
  restricted?: boolean
}>()
</script>

<template>
  <div class="auth-shell">
    <div class="auth-shell__scroll">
      <div class="auth-shell__brand">
        <Brand :sub="brandSub ?? undefined" />
        <LangSwitch class="auth-shell__lang" />
      </div>
      <div class="auth-shell__card">
        <slot />
      </div>
    </div>
    <SiteFooter :restricted="restricted" />
  </div>
</template>

<style scoped lang="scss">
.auth-shell {
  display: grid;
  grid-template-rows: minmax(0, 1fr) auto;
  min-height: 100dvh;

  // 内容超过一屏时整页滚动，由 html / body 承担；这里的滚动区只是让页脚在内容少时也贴在底部
  &__scroll {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    align-content: start;
    gap: 14px;
    min-height: 0;
    padding: 18px 16px 16px;
  }

  &__brand {
    position: relative;
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: 10px;
    padding: 6px 2px;

    :deep(.brand) {
      padding: 0;
    }
  }

  &__lang {
    position: absolute;
    top: -4px;
    right: 0;
  }

  &__card {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 12px;
    padding: 18px 16px 16px;
    border: 1px solid #e7e9f6;
    border-radius: 18px;
    background: rgb(255 255 255 / 90%);
    box-shadow: 0 16px 36px -28px rgb(76 81 191 / 45%);
  }
}
</style>
