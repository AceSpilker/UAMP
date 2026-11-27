<!-- 授权码明文一次性展示（手机，Vant）：与 PC 的 CodeRevealDialog 行为一致——
     明文只展示这一次，不能点遮罩关闭，必须点"我已妥善保存"；系统生成的这一批可"重新生成"。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import {copyText} from '@/utils/clipboard'
import {formatAuthCode} from '@/utils/authCode'
import {formatDateTime, formatDuration} from '@/composables/useLocaleFormat'
import {confirm, toast} from '@/ui/feedback'
import type {AuthCodeKind} from '@/types'

export interface RevealCode {
  id: number
  code: string
}

const props = withDefaults(
  defineProps<{
    show: boolean
    codes: RevealCode[]
    kind: AuthCodeKind
    name?: string
    validUntil?: string | null
    concurrent?: number
    duration?: number
    regenerable?: boolean
    regenerating?: boolean
  }>(),
  {name: '', validUntil: null, concurrent: 0, duration: 0, regenerable: false, regenerating: false},
)
const emit = defineEmits<{
  'update:show': [value: boolean]
  regenerate: []
}>()

const {t} = useI18n()
const copiedId = ref<number | null>(null)

const count = computed(() => props.codes.length)
const formatted = computed(() =>
  props.codes.map((item) => ({...item, text: formatAuthCode(item.code, props.kind)})),
)

async function copy(text: string, id: number | null) {
  const ok = await copyText(text)
  if (ok) {
    copiedId.value = id
    if (id !== null) {
      window.setTimeout(() => {
        copiedId.value = null
      }, 1500)
    }
  }
  void toast(ok ? t('common.copied') : t('common.copyFailed'), ok ? 'success' : 'error')
}

async function copyAll() {
  await copy(formatted.value.map((item) => item.text).join('\n'), null)
}

async function onRegenerate() {
  const ok = await confirm({
    title: t('component.reveal.regenerate'),
    message: t('component.reveal.regenerateConfirm', {n: count.value}),
    confirmText: t('component.reveal.regenerate'),
    cancelText: t('common.cancel'),
    danger: true,
  })
  if (ok) emit('regenerate')
}
</script>

<template>
  <van-popup
    :show="props.show"
    position="bottom"
    round
    :close-on-click-overlay="false"
    :style="{maxHeight: '94%'}"
    class="reveal"
    @update:show="emit('update:show', $event)"
  >
    <div class="reveal__body">
      <b class="reveal__title" role="heading" aria-level="2">{{ t('component.reveal.title') }}</b>
      <p class="reveal__count">{{ t('component.reveal.count', {n: count}) }}</p>
      <p v-if="count > 1" class="reveal__note">
        {{ t('component.reveal.sharedNote', {n: count}) }}
      </p>

      <dl class="reveal__meta">
        <template v-if="props.name">
          <dt>{{ t('component.reveal.name') }}</dt>
          <dd>{{ props.name }}</dd>
        </template>
        <template v-if="props.validUntil">
          <dt>{{ t('component.reveal.validUntil') }}</dt>
          <dd>{{ formatDateTime(props.validUntil) }}</dd>
        </template>
        <template v-if="props.duration">
          <dt>{{ t('component.reveal.duration') }}</dt>
          <dd>{{ formatDuration(props.duration) }}</dd>
        </template>
        <template v-if="props.concurrent">
          <dt>{{ t('component.reveal.concurrent') }}</dt>
          <dd>{{ props.concurrent }}</dd>
        </template>
      </dl>

      <p class="reveal__warning">{{ t('component.reveal.warning') }}</p>

      <ul class="reveal__list">
        <li v-for="item in formatted" :key="item.id" class="reveal__row">
          <code class="reveal__code u-mono">{{ item.text }}</code>
          <van-button size="small" plain type="primary" @click="copy(item.text, item.id)">
            {{ copiedId === item.id ? t('common.copied') : t('common.copy') }}
          </van-button>
        </li>
      </ul>
    </div>
    <div class="reveal__foot">
      <van-button v-if="count > 1" plain @click="copyAll()">{{ t('common.copyAll') }}</van-button>
      <van-button
        v-if="props.regenerable"
        plain
        :loading="props.regenerating"
        @click="onRegenerate()"
      >
        {{ t('component.reveal.regenerate') }}
      </van-button>
      <van-button type="primary" @click="emit('update:show', false)">
        {{ t('component.reveal.saved') }}
      </van-button>
    </div>
  </van-popup>
</template>

<style scoped lang="scss">
.reveal {
  display: grid;
  grid-template-rows: minmax(0, 1fr) auto;
  overflow: hidden;

  &__body {
    min-height: 0;
    padding: 16px 16px 4px;
    overflow: auto;
    overscroll-behavior: contain;
  }

  &__title {
    display: block;
    padding-bottom: 4px;
    font-size: 16px;
    font-weight: 800;
    text-align: center;
  }

  &__count {
    margin: 6px 0 0;
    font-size: 13.5px;
    font-weight: 700;
  }

  &__note {
    margin: 2px 0 0;
    font-size: 12px;
    color: var(--u-text-3);
  }

  &__meta {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    gap: 5px 16px;
    margin: 10px 0 0;
    padding: 10px 12px;
    border: 1px solid #eceefa;
    border-radius: 12px;
    background: #f8f9ff;

    dt {
      font-size: 12.5px;
      color: var(--u-text-3);
      white-space: nowrap;
    }

    dd {
      min-width: 0;
      margin: 0;
      font-size: 12.5px;
      font-weight: 600;
      overflow-wrap: anywhere;
    }
  }

  &__warning {
    margin: 10px 0 0;
    padding: 8px 10px;
    border: 1px solid #fbe3ad;
    border-radius: 10px;
    font-size: 12.5px;
    line-height: 1.6;
    color: #b45309;
    background: #fff7e0;
  }

  &__list {
    display: grid;
    grid-template-columns: minmax(0, 1fr);
    gap: 8px;
    max-height: 240px;
    margin: 10px 0 0;
    padding: 0;
    overflow: auto;
    overscroll-behavior: contain;
    list-style: none;
  }

  &__row {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
    padding: 8px 8px 8px 12px;
    border: 1px solid #eceefa;
    border-radius: 10px;
    background: #fafbff;

    :deep(.van-button) {
      height: 36px;
    }
  }

  &__code {
    min-width: 0;
    font-size: 14px;
    font-weight: 700;
    letter-spacing: 0.5px;
    color: #4338ca;
    overflow-wrap: anywhere;
  }

  &__foot {
    display: grid;
    grid-auto-flow: column;
    grid-auto-columns: minmax(0, 1fr);
    gap: 10px;
    padding: 12px 16px calc(14px + env(safe-area-inset-bottom));
    border-top: 1px solid #eef0f8;

    :deep(.van-button) {
      height: 44px;
    }
  }
}
</style>
