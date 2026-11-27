<!-- 手机端的日期时间选择（底部弹层）：日期 + 时间两栏（van-picker-group 的 tab），确定后回传
     "YYYY-MM-DD HH:mm:ss" 字符串；clearable 时工具条上有"清除"。时间按北京时间字符串原样使用，不做时区换算。 -->
<script setup lang="ts">
import {computed, ref, watch} from 'vue'
import {useI18n} from 'vue-i18n'
import {beijingNow} from '@/utils/time'

const props = withDefaults(
  defineProps<{
    show: boolean
    title: string
    /** 当前值："YYYY-MM-DD HH:mm:ss"，空表示未选择 */
    value?: string
    clearable?: boolean
  }>(),
  {value: '', clearable: false},
)
const emit = defineEmits<{
  'update:show': [value: boolean]
  /** 确定选择：回传完整时间字符串；清除时回传空串 */
  confirm: [value: string]
}>()

const {t} = useI18n()

const MIN_DATE = new Date(2020, 0, 1)
const MAX_DATE = new Date(2037, 11, 31)

const dateParts = ref<string[]>([])
const timeParts = ref<string[]>([])
const tab = ref(0)

/** 把 "YYYY-MM-DD HH:mm:ss" 拆成两组滚轮的值；没有值时用当前时刻 */
function splitValue(value: string) {
  const match = /^(\d{4})-(\d{2})-(\d{2}) (\d{2}):(\d{2}):(\d{2})$/.exec(value.trim())
  const base = match ? [match[1], match[2], match[3]] : beijingNow().format('YYYY-MM-DD').split('-')
  const time = match ? [match[4], match[5], match[6]] : beijingNow().format('HH:mm:ss').split(':')
  dateParts.value = base
  timeParts.value = time
}

watch(
  () => props.show,
  (show) => {
    if (show) {
      splitValue(props.value)
      tab.value = 0
    }
  },
)

const tabs = computed(() => [t('auth.field.date'), t('auth.field.time')])

function onConfirm() {
  emit('confirm', `${dateParts.value.join('-')} ${timeParts.value.join(':')}`)
  emit('update:show', false)
}

function onClear() {
  emit('confirm', '')
  emit('update:show', false)
}

function onCancel() {
  emit('update:show', false)
}
</script>

<template>
  <van-popup
    :show="props.show"
    position="bottom"
    round
    :style="{maxHeight: '90%'}"
    @update:show="emit('update:show', $event)"
  >
    <div class="dtp">
      <div class="dtp__bar">
        <button type="button" class="dtp__act" @click="onCancel">{{ t('common.cancel') }}</button>
        <b class="dtp__title">{{ props.title }}</b>
        <span class="dtp__acts">
          <button
            v-if="props.clearable"
            type="button"
            class="dtp__act dtp__act--clear"
            @click="onClear"
          >
            {{ t('auth.field.clear') }}
          </button>
          <button type="button" class="dtp__act dtp__act--ok" @click="onConfirm">
            {{ t('common.confirm') }}
          </button>
        </span>
      </div>
      <van-picker-group v-model:active-tab="tab" :tabs="tabs" :show-toolbar="false">
        <van-date-picker
          v-model="dateParts"
          :columns-type="['year', 'month', 'day']"
          :min-date="MIN_DATE"
          :max-date="MAX_DATE"
          :title="t('auth.field.date')"
          :show-toolbar="false"
        />
        <van-time-picker
          v-model="timeParts"
          :columns-type="['hour', 'minute', 'second']"
          :title="t('auth.field.time')"
          :show-toolbar="false"
        />
      </van-picker-group>
    </div>
  </van-popup>
</template>

<style scoped lang="scss">
.dtp {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
}

.dtp__bar {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr) max-content;
  align-items: center;
  gap: 12px;
  padding: 14px 16px 6px;
}

.dtp__title {
  overflow: hidden;
  font-size: 15px;
  font-weight: 700;
  text-align: center;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.dtp__acts {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 16px;
}

.dtp__act {
  padding: 0;
  border: 0;
  font: inherit;
  font-size: 14px;
  color: var(--u-text-3);
  background: none;
  cursor: pointer;

  &--clear {
    color: var(--u-text-2);
  }

  &--ok {
    font-weight: 700;
    color: var(--u-primary);
  }
}
</style>
