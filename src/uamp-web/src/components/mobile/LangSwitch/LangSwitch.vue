<!-- 语言切换（手机，Vant）："中文 / EN" 两段式按钮。PC 上是 components/pc 下的另一个实现，调用的都是同一个 setLocale() -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {LOCALES, setLocale} from '@/i18n'

const {t, locale} = useI18n()
const current = computed(() => locale.value)

function labelOf(code: string): string {
  return code === 'en-US' ? t('lang.en') : t('lang.zh')
}
</script>

<template>
  <div class="lang-switch" role="group" :aria-label="t('lang.label')">
    <van-button
      v-for="code in LOCALES"
      :key="code"
      size="small"
      :type="current === code ? 'primary' : 'default'"
      :plain="current !== code"
      :aria-pressed="current === code"
      :aria-label="t('lang.switchTo', {name: labelOf(code)})"
      @click="setLocale(code)"
    >
      {{ labelOf(code) }}
    </van-button>
  </div>
</template>

<style scoped lang="scss">
.lang-switch {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  padding: 2px;
  border: 1px solid #e3e6f2;
  border-radius: 99px;
  background: #eef0f8;
  font-size: 12px;
  font-weight: 650;

  :deep(.van-button) {
    // 两段按钮之间不留缝
    border: 0;
    border-radius: 99px;

    &::before {
      display: none;
    }

    & + .van-button {
      margin-left: 0;
    }
  }
}
</style>
