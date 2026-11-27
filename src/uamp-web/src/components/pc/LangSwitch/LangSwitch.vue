<!-- 语言切换（PC 与平板，Element Plus）："中文 / EN" 两段式按钮。手机上是 components/mobile 下的另一个实现，调用的都是同一个 setLocale() -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {LOCALES, setLocale} from '@/i18n'

const {t, locale} = useI18n()

const current = computed<string>({
  get: () => locale.value,
  set: (value: string) => setLocale(value as (typeof LOCALES)[number]),
})

/** 两种语言的按钮文案：中文显示"中文"，英文显示"EN" */
function labelOf(code: string): string {
  return code === 'en-US' ? t('lang.en') : t('lang.zh')
}
</script>

<template>
  <el-radio-group v-model="current" class="lang-switch" size="small" :aria-label="t('lang.label')">
    <el-radio-button
      v-for="code in LOCALES"
      :key="code"
      :value="code"
      :aria-label="t('lang.switchTo', {name: labelOf(code)})"
    >
      {{ labelOf(code) }}
    </el-radio-button>
  </el-radio-group>
</template>

<style scoped lang="scss">
.lang-switch {
  // 当前语言的按钮用主色，与原型里的高亮一致
  --el-radio-button-checked-bg-color: var(--u-primary);
  --el-radio-button-checked-text-color: #fff;
  --el-radio-button-checked-border-color: var(--u-primary);
  --el-border-radius-base: 99px;

  :deep(.el-radio-button__inner) {
    padding-top: 5px;
    padding-bottom: 5px;
    font-size: 12px;
    font-weight: 650;
    line-height: 1;
  }

  :deep(.el-radio-button:first-child .el-radio-button__inner) {
    border-radius: 99px 0 0 99px;
  }

  :deep(.el-radio-button:last-child .el-radio-button__inner) {
    border-radius: 0 99px 99px 0;
  }
}
</style>
