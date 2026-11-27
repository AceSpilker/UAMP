<!-- 登录类页面（授权验证页、后台登录页）在 PC 与平板上的外壳：左边品牌区（标题、说明、三个卖点），右边表单卡片；
     语言切换在右上角，底部是备案页脚。表单本体由各页面自己的 Pc.vue 通过默认插槽放进来。
     平板与小窗口：标题与三个卖点横排在上，表单在下。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import SiteFooter from '@/components/common/SiteFooter/SiteFooter.vue'
import Brand from '@/components/common/Brand/Brand.vue'
import LangSwitch from '@/components/pc/LangSwitch/LangSwitch.vue'
import {usePlatformStore} from '@/stores/platform'
import type {AuthFeature} from '@/types'

const props = defineProps<{
  /** 品牌区的大标题 */
  heroTitle: string
  heroSub: string
  features: AuthFeature[]
  /** 表单栏品牌名称下面的一行小字；不传时后台页面用"××管理后台" */
  brandSub?: string | null
  /** 页脚版权后面是否带"仅限授权用户访问"（门户验证页） */
  restricted?: boolean
}>()

const {t} = useI18n()
const platform = usePlatformStore()

const brandCaption = () => props.brandSub ?? t('brand.adminName', {name: platform.shortName})
</script>

<template>
  <div class="auth-shell">
    <section class="auth-shell__hero" aria-hidden="true">
      <span class="auth-shell__blob auth-shell__blob--1"></span>
      <span class="auth-shell__blob auth-shell__blob--2"></span>
      <span class="auth-shell__blob auth-shell__blob--3"></span>
      <span class="auth-shell__ring auth-shell__ring--1"></span>
      <span class="auth-shell__ring auth-shell__ring--2"></span>
      <div class="auth-shell__hero-inner">
        <h2 class="auth-shell__title">{{ heroTitle }}</h2>
        <p class="auth-shell__sub">{{ heroSub }}</p>
        <ul class="auth-shell__feats">
          <li v-for="item in features" :key="item.title" class="auth-shell__feat">
            <span class="auth-shell__feat-ico tone--indigo" aria-hidden="true"></span>
            <span class="auth-shell__feat-text">
              <b>{{ item.title }}</b>
              <i>{{ item.desc }}</i>
            </span>
          </li>
        </ul>
      </div>
    </section>

    <section class="auth-shell__panel">
      <div class="auth-shell__lang"><LangSwitch /></div>
      <div class="auth-shell__card">
        <div class="auth-shell__brand">
          <Brand :sub="brandCaption()" />
        </div>
        <slot />
      </div>
    </section>

    <SiteFooter class="auth-shell__footer" :restricted="restricted" />
  </div>
</template>

<style scoped lang="scss">
@use '../../../styles/breakpoints' as *;

.auth-shell {
  position: relative;
  display: grid;
  grid-template-columns: 1.12fr 1fr;
  grid-template-areas:
    'hero panel'
    'footer footer';
  grid-template-rows: minmax(0, 1fr) auto;
  min-height: 100dvh;

  @include tablet-down {
    grid-template-columns: minmax(0, 1fr);
    grid-template-areas:
      'hero'
      'panel'
      'footer';
  }
}

.auth-shell__hero {
  position: relative;
  display: grid;
  grid-area: hero;
  align-content: center;
  min-width: 0;
  padding: 34px 36px 26px;
  overflow: hidden;
  background: linear-gradient(135deg, #e7eaff 0%, #f0e5ff 48%, #ffe6f2 100%);

  @include tablet-down {
    padding-bottom: 20px;
  }
}

.auth-shell__hero-inner {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  gap: 10px;
  max-width: 460px;

  @include tablet-down {
    max-width: none;
  }
}

.auth-shell__title {
  margin: 0;
  font-size: 27px;
  line-height: 1.35;
  font-weight: 800;
  letter-spacing: 0.3px;
  background: linear-gradient(90deg, #3730a3, #7e22ce 60%, #be185d);
  background-clip: text;
  color: transparent;
}

.auth-shell__sub {
  margin: 0;
  font-size: 14.5px;
  line-height: 1.75;
  color: #4b5168;
}

.auth-shell__feats {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 10px;
  margin: 14px 0 0;
  padding: 0;
  list-style: none;

  @include tablet-down {
    // 平板与小窗口：三个卖点横排
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

.auth-shell__feat {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: center;
  gap: 12px;
  min-width: 0;
  padding: 10px 14px;
  border: 1px solid rgb(255 255 255 / 90%);
  border-radius: 14px;
  background: rgb(255 255 255 / 64%);
  backdrop-filter: blur(10px);
  box-shadow: 0 10px 24px -18px rgb(31 36 55 / 40%);
}

.auth-shell__feat-ico {
  width: 30px;
  height: 30px;
  border-radius: 9px;
  background: linear-gradient(135deg, var(--u-tone-2), var(--u-tone));
  box-shadow:
    0 8px 16px -8px var(--u-tone-glow),
    inset 0 1px 0 rgb(255 255 255 / 35%);

  &::before {
    content: '';
    display: block;
    width: 12px;
    height: 7px;
    margin: 11px auto 0;
    border-bottom: 2px solid #fff;
    border-left: 2px solid #fff;
    transform: rotate(-45deg);
  }
}

.auth-shell__feat-text {
  display: grid;
  min-width: 0;

  b {
    font-size: 14px;
    font-weight: 700;
  }

  i {
    font-size: 12.5px;
    font-style: normal;
    color: #5b6078;
  }
}

.auth-shell__blob {
  position: absolute;
  border-radius: 50%;
  filter: blur(46px);
  pointer-events: none;

  &--1 {
    top: -90px;
    left: -70px;
    width: 280px;
    height: 280px;
    background: #7c8bff;
  }

  &--2 {
    top: 6%;
    right: -110px;
    width: 320px;
    height: 320px;
    background: #f2a3e2;
  }

  &--3 {
    bottom: -160px;
    left: 18%;
    width: 300px;
    height: 300px;
    background: #7ee7f5;
  }
}

.auth-shell__ring {
  position: absolute;
  border: 1.5px solid rgb(255 255 255 / 85%);
  border-radius: 50%;
  pointer-events: none;

  &--1 {
    right: -40px;
    bottom: 12%;
    width: 220px;
    height: 220px;
  }

  &--2 {
    top: 10%;
    left: 46%;
    width: 120px;
    height: 120px;
    border-color: rgb(255 255 255 / 60%);
  }
}

.auth-shell__panel {
  position: relative;
  display: grid;
  grid-area: panel;
  align-content: center;
  justify-items: center;
  min-width: 0;
  padding: 28px;
  background:
    radial-gradient(70% 55% at 100% 0%, #f1ecff 0%, rgb(255 255 255 / 0%) 70%),
    radial-gradient(60% 50% at 0% 100%, #e6f6ff 0%, rgb(255 255 255 / 0%) 70%), #fff;
}

.auth-shell__lang {
  position: absolute;
  top: 18px;
  right: 22px;
  z-index: 5;
}

.auth-shell__card {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
  width: 360px;
  max-width: 100%;
}

.auth-shell__brand {
  // 卡片顶部的平台名称
  :deep(.brand) {
    padding: 0;
  }

  :deep(.brand__name) {
    font-size: 15px;
  }
}

.auth-shell__footer {
  grid-area: footer;
}
</style>
