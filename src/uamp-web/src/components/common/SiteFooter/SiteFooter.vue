<!-- 备案页脚：版权、ICP 备案号、带徽标的公安备案号。用在门户验证页、门户首页与后台登录页的底部。
     编号与链接来自系统参数（平台公开接口），某一项为空时只隐藏那一项；版权始终显示。
     restricted：版权后面带一句"仅限授权用户访问"（门户验证页）。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import policeBadge from '@/assets/beian.png'
import {usePlatformStore} from '@/stores/platform'
import {beijingNow} from '@/utils/time'

withDefaults(defineProps<{restricted?: boolean}>(), {restricted: false})

const {t} = useI18n()
const platform = usePlatformStore()
// 年份按北京时间取（页面上的时间一律是北京时间）
const year = computed(() => beijingNow().year())
</script>

<template>
  <footer class="site-footer">
    <span class="site-footer__item">
      {{ t('footer.copyright', {year, name: platform.displayName}) }}
      <template v-if="restricted"> · {{ t('footer.authorizedOnly') }}</template>
    </span>
    <a
      v-if="platform.icpNumber"
      class="site-footer__item site-footer__link"
      :href="platform.icpLink"
      target="_blank"
      rel="noopener noreferrer"
    >
      {{ t('footer.icp', {number: platform.icpNumber}) }}
    </a>
    <a
      v-if="platform.policeRecordNumber"
      class="site-footer__item site-footer__link site-footer__police"
      :href="platform.policeRecordUrl"
      target="_blank"
      rel="noreferrer"
    >
      <img :src="policeBadge" alt="" width="14" height="16" />
      <span class="site-footer__text">{{
        t('footer.policeRecord', {number: platform.policeRecordNumber})
      }}</span>
    </a>
  </footer>
</template>

<style scoped lang="scss">
@use '../../../styles/breakpoints' as *;

.site-footer {
  display: grid;
  grid-template-columns: repeat(3, max-content);
  align-items: center;
  justify-content: center;
  gap: 4px 14px;
  padding: 9px 16px;
  font-size: 12px;
  color: var(--u-text-3); // 两端共用的组件只用项目变量，不用组件库的变量
  border-top: 1px solid rgb(99 102 241 / 10%);
  background: rgb(255 255 255 / 82%);

  @include tablet-down {
    // 放不下三个：版权占一行，两个备案号占一行
    grid-template-columns: repeat(2, max-content);

    > :first-child {
      grid-column: 1 / -1;
    }
  }

  @include mobile {
    // 手机：固定两行——版权占满一行，两个备案号各占一半
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 3px 12px;
    padding: 8px 14px calc(8px + env(safe-area-inset-bottom));
    font-size: 11.5px;
  }
}

.site-footer__link {
  color: inherit;
  text-decoration: none;
  border-bottom: 1px dashed var(--u-border);
}

.site-footer__police {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 4px;
  border-bottom: 0;

  img {
    display: block;
    width: 14px;
    height: 16px;
  }
}

@include mobile {
  // 手机上文字不换行，放不下以省略号结尾。写在基础规则之后，覆盖才生效
  .site-footer__item {
    min-width: 0;
    text-align: center;
    overflow: hidden;
    text-overflow: ellipsis;
    white-space: nowrap;
  }

  .site-footer__link {
    border-bottom: 0;
  }

  .site-footer__police {
    display: block; // 从 inline-grid 改成普通块，省略号才作用于图标后面的一整段文字

    img {
      display: inline-block;
      margin-right: 3px;
      vertical-align: -3px;
    }
  }
}
</style>
