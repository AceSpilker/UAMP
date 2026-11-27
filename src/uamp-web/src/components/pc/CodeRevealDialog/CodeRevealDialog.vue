<!-- 授权码明文一次性展示：生成或重新签发成功后弹出。明文只在这一次响应里出现，关闭后无法再次查看。
     列表里的每个授权码带一个复制按钮，也可以一次全部复制。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import {copyText} from '@/utils/clipboard'
import {formatAuthCode} from '@/utils/authCode'
import {formatDuration, formatDateTime} from '@/composables/useLocaleFormat'
import {confirm, toast} from '@/ui/feedback'
import type {AuthCodeKind} from '@/types'

/** 一条明文授权码 */
export interface RevealCode {
  id: number
  code: string
}

const props = withDefaults(
  defineProps<{
    modelValue: boolean
    codes: RevealCode[]
    kind: AuthCodeKind
    /** 授权码名称（一批共用） */
    name?: string
    /** 有效期至；空表示不限 */
    validUntil?: string | null
    /** 并发上限；0 表示不限 */
    concurrent?: number
    /** 会话时长（分钟） */
    duration?: number
    /** 是否显示"重新生成"按钮（结果弹窗里有） */
    regenerable?: boolean
    regenerating?: boolean
  }>(),
  {name: '', validUntil: null, concurrent: 0, duration: 0, regenerable: false, regenerating: false},
)
const emit = defineEmits<{
  'update:modelValue': [value: boolean]
  /** 点了"重新生成"并确认：页面按相同设置再生成一批，旧的作废 */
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
  <el-dialog
    :model-value="modelValue"
    :title="t('component.reveal.title')"
    width="540px"
    align-center
    :close-on-click-modal="false"
    class="code-reveal"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div class="code-reveal__body">
      <p class="code-reveal__count">{{ t('component.reveal.count', {n: count}) }}</p>
      <p v-if="count > 1" class="code-reveal__note">
        {{ t('component.reveal.sharedNote', {n: count}) }}
      </p>

      <dl class="code-reveal__meta">
        <template v-if="name">
          <dt>{{ t('component.reveal.name') }}</dt>
          <dd>{{ name }}</dd>
        </template>
        <template v-if="validUntil">
          <dt>{{ t('component.reveal.validUntil') }}</dt>
          <dd>{{ formatDateTime(validUntil) }}</dd>
        </template>
        <template v-if="duration">
          <dt>{{ t('component.reveal.duration') }}</dt>
          <dd>{{ formatDuration(duration) }}</dd>
        </template>
        <template v-if="concurrent">
          <dt>{{ t('component.reveal.concurrent') }}</dt>
          <dd>{{ concurrent }}</dd>
        </template>
      </dl>

      <el-alert
        class="code-reveal__alert"
        type="warning"
        show-icon
        :closable="false"
        :title="t('component.reveal.warning')"
      />

      <ul class="code-reveal__list">
        <li v-for="item in formatted" :key="item.id" class="code-reveal__row">
          <code class="code-reveal__code u-mono">{{ item.text }}</code>
          <el-button
            link
            type="primary"
            :aria-label="t('common.copy')"
            @click="copy(item.text, item.id)"
          >
            {{ copiedId === item.id ? t('common.copied') : t('common.copy') }}
          </el-button>
        </li>
      </ul>
    </div>

    <template #footer>
      <div class="code-reveal__footer">
        <el-button v-if="count > 1" @click="copyAll">{{ t('common.copyAll') }}</el-button>
        <el-button v-if="regenerable" :loading="regenerating" @click="onRegenerate">
          {{ t('component.reveal.regenerate') }}
        </el-button>
        <el-button type="primary" @click="emit('update:modelValue', false)">{{
          t('component.reveal.saved')
        }}</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped lang="scss">
.code-reveal__body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 12px;
}

.code-reveal__count {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
}

.code-reveal__note {
  margin: -6px 0 0;
  font-size: 12.5px;
  color: var(--u-text-3);
}

.code-reveal__meta {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  gap: 6px 16px;
  margin: 0;
  padding: 10px 12px;
  border: 1px solid #eceefa;
  border-radius: 12px;
  background: #f8f9ff;

  dt {
    font-size: 13px;
    color: var(--u-text-3);
    white-space: nowrap;
  }

  dd {
    min-width: 0;
    margin: 0;
    font-size: 13px;
    font-weight: 600;
    overflow-wrap: anywhere;
  }
}

.code-reveal__list {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  max-height: 260px;
  margin: 0;
  padding: 0;
  overflow: auto;
  overscroll-behavior: contain;
  list-style: none;
}

.code-reveal__row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  gap: 10px;
  padding: 8px 8px 8px 12px;
  border: 1px solid #eceefa;
  border-radius: 10px;
  background: #fafbff;
}

.code-reveal__code {
  min-width: 0;
  font-size: 14px;
  font-weight: 700;
  letter-spacing: 0.5px;
  color: #4338ca;
  overflow-wrap: anywhere;
}

.code-reveal__footer {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  justify-content: end;
  gap: 10px;

  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}
</style>
