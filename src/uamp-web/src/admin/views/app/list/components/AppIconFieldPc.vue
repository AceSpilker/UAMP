<!-- 应用图标栏（PC 与平板，Element Plus）：当前图标、来源、探测时间与结果；
     重新探测 / 上传图片 / 图标变化时自动更新。新增（未保存）时按钮禁用并提示先保存。 -->
<script setup lang="ts">
import {ref} from 'vue'
import {useI18n} from 'vue-i18n'
import AppIcon from '@/components/common/AppIcon/AppIcon.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatDateTime} from '@/composables/useLocaleFormat'
import {statusProps} from '@/utils/dict'
import type {IconSource, IconStatus} from '@/types'

const props = withDefaults(
  defineProps<{
    /** 新增模式（应用还没保存）：按钮禁用，提示保存后才能探测 */
    createMode?: boolean
    icon?: string
    appName?: string
    source?: IconSource
    checkedAt?: string | null
    status?: IconStatus | null
    errorText?: string | null
    autoRefresh?: boolean
    probing?: boolean
    uploading?: boolean
  }>(),
  {
    createMode: false,
    icon: '',
    appName: '',
    source: '',
    checkedAt: null,
    status: null,
    errorText: null,
    autoRefresh: true,
    probing: false,
    uploading: false,
  },
)
const emit = defineEmits<{
  probe: []
  upload: [file: File]
  'update:autoRefresh': [value: boolean]
}>()

const {t} = useI18n()
const fileEl = ref<HTMLInputElement | null>(null)

function pick() {
  fileEl.value?.click()
}

function onFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = '' // 清掉选中，连续选择同一个文件也能再次触发
  if (file) emit('upload', file)
}

function onAutoRefresh(value: string | number | boolean) {
  emit('update:autoRefresh', Boolean(value))
}
</script>

<template>
  <div class="icon-field">
    <AppIcon :icon="props.icon" :name="props.appName" size="lg" />
    <div class="icon-field__body">
      <b class="icon-field__title">
        {{ props.icon ? t('app.list.iconHas') : t('app.list.iconNone') }}
      </b>
      <span class="icon-field__meta">
        <StatusTag v-bind="statusProps('iconSource', props.source)" />
        <i>
          {{
            props.checkedAt
              ? t('app.list.iconProbedAt', {time: formatDateTime(props.checkedAt)})
              : t('app.list.iconNotProbed')
          }}
        </i>
      </span>
      <span v-if="props.status && props.status !== 'ok'" class="icon-field__reason">
        {{ statusProps('iconStatus', props.status).label }}
        <template v-if="props.errorText"> · {{ props.errorText }}</template>
      </span>
      <div class="icon-field__acts">
        <el-button
          size="small"
          :loading="props.probing"
          :disabled="props.createMode"
          @click="emit('probe')"
        >
          {{ t('app.list.iconProbe') }}
        </el-button>
        <el-button
          size="small"
          :loading="props.uploading"
          :disabled="props.createMode"
          @click="pick"
        >
          {{ t('app.list.iconUpload') }}
        </el-button>
        <span class="icon-field__switch">
          <el-switch
            :model-value="props.autoRefresh"
            :disabled="props.createMode"
            size="small"
            @change="onAutoRefresh"
          />
          <span>{{ t('app.list.form.iconAutoRefresh') }}</span>
        </span>
      </div>
      <p class="icon-field__tip">
        {{ props.createMode ? t('app.list.iconNeedSave') : t('app.list.iconTip') }}
      </p>
    </div>
    <input
      ref="fileEl"
      type="file"
      accept=".png,.jpg,.jpeg,.svg,image/png,image/jpeg,image/svg+xml"
      class="icon-field__file"
      aria-hidden="true"
      tabindex="-1"
      @change="onFile"
    />
  </div>
</template>

<style scoped lang="scss">
.icon-field {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  align-items: start;
  gap: 12px;
  width: 100%;
  padding: 12px 14px;
  border: 1px solid #ecefea;
  border-radius: 12px;
  background: #f8f9ff;
}

.icon-field__body {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  justify-items: start;
  gap: 7px;
  min-width: 0;
}

.icon-field__title {
  font-size: 14px;
  font-weight: 700;
}

.icon-field__meta {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 8px;

  i {
    overflow: hidden;
    font-size: 12px;
    font-style: normal;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.icon-field__reason {
  font-size: 12px;
  color: var(--u-warning);
}

.icon-field__acts {
  display: grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 10px 12px;

  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}

.icon-field__switch {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  gap: 6px;
  font-size: 13px;
  color: var(--u-text-2);
}

.icon-field__tip {
  margin: 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--u-text-3);
}

.icon-field__file {
  position: absolute;
  width: 1px;
  height: 1px;
  overflow: hidden;
  opacity: 0;
}
</style>
