<!-- 状态标签：颜色由色调决定（ok 绿、warn 橙、bad 红、mute 灰、info 紫），文案由调用方从语言包取。
     两端的状态标签都用它；色调与语言包键的映射见 utils/dict.ts 的 statusProps()。 -->
<script setup lang="ts">
import type {Tone} from '@/utils/dict'

defineProps<{
  tone: Tone
  label: string
}>()
</script>

<template>
  <span class="status-tag" :class="`status-tag--${tone}`">{{ label }}</span>
</template>

<style scoped lang="scss">
.status-tag {
  display: inline-block;
  padding: 0 9px;
  border: 1px solid transparent;
  border-radius: 99px;
  font-size: 12px;
  font-weight: 600;
  line-height: 22px;
  white-space: nowrap;

  &--ok {
    color: #15803d;
    background: linear-gradient(180deg, #f1fcf4, #e1f8e8);
    border-color: #a9e7bd;
  }

  &--warn {
    color: #b45309;
    background: linear-gradient(180deg, #fffbeb, #fdf0cf);
    border-color: #fbd38d;
  }

  &--bad {
    color: #be123c;
    background: linear-gradient(180deg, #fff3f4, #ffe3e7);
    border-color: #fcb9c4;
  }

  &--mute {
    color: #475569;
    background: linear-gradient(180deg, #f8fafc, #eef2f7);
    border-color: #d6dde8;
  }

  &--info {
    color: #4338ca;
    background: linear-gradient(180deg, #f2f3ff, #e4e7ff);
    border-color: #c3caff;
  }
}
</style>
