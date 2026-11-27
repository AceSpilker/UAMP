<!-- 新增 / 编辑代理规则的表单（手机，Vant）。放在 FormSheet 里；选择类字段用滚轮选择器。 -->
<script setup lang="ts">
import {computed, ref} from 'vue'
import {useI18n} from 'vue-i18n'
import {useViewProps} from '@/composables/useViewProps'
import {dictLabel} from '@/utils/dict'
import type {RulePageView} from './useRulePage'

const props = defineProps<{state: RulePageView}>()
const {t} = useI18n()
const s = useViewProps(props).state

/** 滚轮选择器：app / scheme / hostHeaderMode 三类 */
interface PickerState {
  key: 'app' | 'scheme' | 'host'
  title: string
  columns: {text: string; value: number | string}[]
  value: number | string
}
const picker = ref<PickerState | null>(null)

const appName = computed(() => s.apps.find((a) => a.id === s.form.application_id)?.name ?? '')

function openPicker(key: PickerState['key']) {
  if (key === 'app') {
    picker.value = {
      key,
      title: t('proxy.field.app'),
      value: s.form.application_id ?? '',
      columns: s.apps.map((a) => ({text: a.name, value: a.id})),
    }
  } else if (key === 'scheme') {
    picker.value = {
      key,
      title: t('proxy.field.targetScheme'),
      value: s.form.target_scheme,
      columns: s.schemeOptions.map((o) => ({text: o.label, value: o.value})),
    }
  } else {
    picker.value = {
      key,
      title: t('proxy.field.hostHeader'),
      value: s.form.host_header_mode,
      columns: s.hostModeOptions.map((o) => ({text: o.label, value: o.value})),
    }
  }
}

function onPick(event: {selectedOptions: Array<{value?: number | string} | undefined>}) {
  const value = event.selectedOptions[0]?.value
  if (picker.value && value !== undefined) {
    if (picker.value.key === 'app') s.form.application_id = Number(value)
    else if (picker.value.key === 'scheme') s.form.target_scheme = value as 'http' | 'https'
    else s.form.host_header_mode = value as 'platform' | 'upstream'
  }
  picker.value = null
}

const modeTip = computed(() =>
  s.form.path_mode === 'strip'
    ? t('proxy.rule.form.modeStripTip')
    : t('proxy.rule.form.modeKeepTip'),
)

const targetNote = computed(() =>
  s.pathCheck.targetAllowed === false
    ? s.pathCheck.targetMessage || t('proxy.rule.form.targetBad')
    : '',
)

const headerCount = computed(() => s.form.extra_headers.length)

/** 端口在表单里允许为空（null），stepper 的取值不含 null：这里做一层换算 */
const portModel = computed<number | undefined>({
  get: () => s.form.target_port ?? undefined,
  set: (v) => {
    s.form.target_port = v ?? null
  },
})
</script>

<template>
  <van-form class="rform-m" @submit="s.submit()">
    <div class="rform-m__sec">{{ t('proxy.rule.form.secBasic') }}</div>
    <van-cell-group inset class="rform-m__group">
      <van-field
        v-model="s.form.name"
        name="name"
        :label="t('proxy.field.name')"
        :placeholder="t('proxy.rule.form.namePh')"
        :error-message="s.errors.name || ''"
        maxlength="50"
      />
      <van-field
        name="application_id"
        :label="t('proxy.field.app')"
        :placeholder="t('proxy.field.appPh')"
        :model-value="appName"
        :error-message="s.errors.application_id || ''"
        readonly
        is-link
        @click="openPicker('app')"
      />
      <van-field
        v-model="s.form.access_path"
        name="access_path"
        class="rform-m__mono"
        :label="t('proxy.field.accessPath')"
        :placeholder="t('proxy.rule.form.pathPh')"
        :error-message="s.errors.access_path || ''"
        clearable
      />
    </van-cell-group>
    <div
      v-if="s.pathCheck.message"
      class="rform-m__tip"
      :class="`rform-m__tip--${s.pathCheck.state}`"
    >
      {{ s.pathCheck.message }}
    </div>
    <div v-if="s.pathCheck.conflicts.length > 0" class="rform-m__conflicts">
      <div v-for="(c, i) in s.pathCheck.conflicts.slice(0, 3)" :key="i" class="rform-m__conflict">
        <span class="u-mono">{{ c.access_path }}</span>
        <span>{{ c.message }}</span>
      </div>
    </div>

    <div class="rform-m__sec">{{ t('proxy.rule.form.secTarget') }}</div>
    <van-cell-group inset class="rform-m__group">
      <van-field
        name="target_scheme"
        :label="t('proxy.field.targetScheme')"
        :model-value="s.form.target_scheme"
        readonly
        is-link
        @click="openPicker('scheme')"
      />
      <van-field
        v-model="s.form.target_host"
        name="target_host"
        class="rform-m__mono"
        :label="t('proxy.field.targetHost')"
        :placeholder="t('proxy.rule.form.hostPh')"
        :error-message="s.errors.target_host || ''"
        clearable
      />
      <p v-if="targetNote" class="rform-m__err">{{ targetNote }}</p>
      <van-field :label="t('proxy.field.targetPort')" center clearable>
        <template #input>
          <van-stepper v-model="portModel" integer :min="1" :max="65535" input-width="72px" />
        </template>
      </van-field>
      <p v-if="s.errors.target_port" class="rform-m__err">{{ s.errors.target_port }}</p>
      <van-field
        v-if="s.form.path_mode === 'strip'"
        v-model="s.form.target_path"
        name="target_path"
        class="rform-m__mono"
        :label="t('proxy.field.targetPath')"
        :error-message="s.errors.target_path || ''"
      />
    </van-cell-group>
    <p v-if="s.form.path_mode === 'strip'" class="rform-m__hint">
      {{ t('proxy.rule.form.targetPathTip') }}
    </p>

    <div class="rform-m__sec">{{ t('proxy.rule.form.secForward') }}</div>
    <van-cell-group inset class="rform-m__group">
      <van-field :label="t('proxy.field.pathMode')" center>
        <template #input>
          <van-radio-group v-model="s.form.path_mode" direction="horizontal">
            <van-radio name="strip">{{ dictLabel('pathMode', 'strip') }}</van-radio>
            <van-radio name="keep">{{ dictLabel('pathMode', 'keep') }}</van-radio>
          </van-radio-group>
        </template>
      </van-field>
      <van-field :label="t('proxy.field.websocket')" center>
        <template #input>
          <van-switch v-model="s.form.enable_websocket" size="22px" />
        </template>
      </van-field>
      <van-field
        name="host_header_mode"
        :label="t('proxy.field.hostHeader')"
        :model-value="
          s.hostModeOptions.find((o) => o.value === s.form.host_header_mode)?.label ?? ''
        "
        readonly
        is-link
        @click="openPicker('host')"
      />
      <van-field :label="t('proxy.field.cookiePath')" center>
        <template #input>
          <van-switch v-model="s.form.rewrite_cookie_path" size="22px" />
        </template>
      </van-field>
      <van-field :label="t('proxy.field.connectTimeout')" center>
        <template #input>
          <van-stepper
            v-model="s.form.connect_timeout"
            integer
            :min="1"
            :max="3600"
            input-width="72px"
          />
        </template>
      </van-field>
      <van-field :label="t('proxy.field.readTimeout')" center>
        <template #input>
          <van-stepper
            v-model="s.form.read_timeout"
            integer
            :min="1"
            :max="3600"
            input-width="72px"
          />
        </template>
      </van-field>
      <van-field :label="t('proxy.field.sendTimeout')" center>
        <template #input>
          <van-stepper
            v-model="s.form.send_timeout"
            integer
            :min="1"
            :max="3600"
            input-width="72px"
          />
        </template>
      </van-field>
    </van-cell-group>
    <p class="rform-m__hint">{{ modeTip }}</p>
    <p class="rform-m__hint">{{ t('proxy.rule.form.wsTip') }}</p>
    <p class="rform-m__hint">{{ t('proxy.rule.form.cookieTip') }}</p>
    <p
      v-if="s.errors.connect_timeout || s.errors.read_timeout || s.errors.send_timeout"
      class="rform-m__err"
    >
      {{ s.errors.connect_timeout || s.errors.read_timeout || s.errors.send_timeout }}
    </p>

    <div class="rform-m__sec">
      {{ t('proxy.rule.form.secHeaders') }}
      <span class="rform-m__sec-note">{{
        t('proxy.rule.form.headerLimit', {n: headerCount})
      }}</span>
    </div>
    <van-cell-group inset class="rform-m__group">
      <div v-for="(h, i) in s.form.extra_headers" :key="i" class="rform-m__header">
        <van-field
          v-model="h.name"
          :label="t('proxy.field.headerName')"
          :placeholder="t('proxy.field.headerName')"
          :error-message="s.errors[`extra_headers.${i}.name`] || ''"
        />
        <van-field
          v-model="h.value"
          :label="t('proxy.field.headerValue')"
          :placeholder="t('proxy.field.headerValue')"
          :error-message="s.errors[`extra_headers.${i}.value`] || ''"
        />
        <van-button
          class="rform-m__del"
          icon="cross"
          plain
          size="small"
          type="danger"
          :aria-label="t('common.delete')"
          @click="s.removeHeader(i)"
        />
      </div>
      <p v-if="s.errors.extra_headers" class="rform-m__err">{{ s.errors.extra_headers }}</p>
    </van-cell-group>
    <div class="rform-m__add">
      <van-button
        plain
        size="small"
        type="primary"
        icon="plus"
        :disabled="headerCount >= 20"
        @click="s.addHeader()"
      >
        {{ t('proxy.rule.form.addHeader') }}
      </van-button>
    </div>

    <div class="rform-m__sec">{{ t('proxy.rule.form.secOther') }}</div>
    <van-cell-group inset class="rform-m__group">
      <van-field :label="t('proxy.field.active')" center>
        <template #input>
          <van-switch v-model="s.form.is_active" size="22px" />
        </template>
      </van-field>
      <van-field
        v-model="s.form.remark"
        name="remark"
        :label="t('proxy.field.remark')"
        type="textarea"
        rows="1"
        autosize
        :maxlength="200"
      />
    </van-cell-group>

    <div class="rform-m__precheck">
      <van-button
        plain
        size="small"
        type="primary"
        :loading="s.prechecking"
        @click="s.runPrecheck()"
      >
        {{ t('proxy.rule.form.precheck') }}
      </van-button>
      <span
        v-if="s.precheckText"
        class="rform-m__pre-text"
        :class="s.precheck?.reachable ? 'is-ok' : 'is-bad'"
      >
        {{ s.precheckText }}
      </span>
    </div>
  </van-form>

  <!-- 滚轮选择器：应用 / 协议 / Host 头 -->
  <van-popup :show="picker !== null" position="bottom" round>
    <van-picker
      v-if="picker"
      :title="picker.title"
      :columns="picker.columns"
      :model-value="[picker.value]"
      :confirm-button-text="t('common.confirm')"
      :cancel-button-text="t('common.cancel')"
      @confirm="onPick"
      @cancel="picker = null"
    />
  </van-popup>
</template>

<style scoped lang="scss">
.rform-m {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  padding-bottom: 8px;

  :deep(.rform-m__mono input) {
    font-family: var(--u-font-mono);
  }
}

.rform-m__sec {
  display: grid;
  grid-template-columns: max-content max-content;
  align-items: baseline;
  gap: 8px;
  padding: 10px 18px 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--u-text-3);
}

.rform-m__sec-note {
  font-weight: 500;
}

.rform-m__group {
  margin: 0;
  overflow: hidden;
  border: 1px solid #e7e9f6;
  border-radius: 14px;

  .rform-m__err {
    margin: 0;
    padding: 4px 16px 8px;
    font-size: 12px;
    color: var(--u-danger);
  }
}

.rform-m__tip {
  margin: 8px 16px 0;
  padding: 8px 10px;
  border-radius: 10px;
  font-size: 12.5px;
  line-height: 1.5;

  &--ok {
    color: #15803d;
    background: #e9fbef;
  }

  &--checking,
  &--idle {
    color: #4338ca;
    background: #eef0ff;
  }

  &--bad,
  &--conflict {
    color: #be123c;
    background: #ffe9ec;
  }
}

.rform-m__conflicts {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 4px;
  margin: 6px 16px 0;
}

.rform-m__conflict {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;
  padding: 6px 10px;
  border-radius: 8px;
  font-size: 12px;
  background: #fff5f5;

  span:last-child {
    color: var(--u-text-2);
    overflow-wrap: anywhere;
  }
}

.rform-m__hint {
  margin: 2px 18px 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--u-text-3);
}

.rform-m__err {
  margin: 4px 18px 0;
  font-size: 12px;
  color: var(--u-danger);
}

.rform-m__header {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) max-content;
  align-items: center;
  border-top: 1px solid #f1f2f8;

  &:first-child {
    border-top: 0;
  }

  > .van-button {
    margin-right: 10px;
  }
}

.rform-m__add {
  display: grid;
  justify-content: start;
  padding: 8px 18px 0;
}

.rform-m__precheck {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: center;
  gap: 10px;
  padding: 10px 18px 0;
}

.rform-m__pre-text {
  font-size: 12.5px;
  line-height: 1.5;

  &.is-ok {
    color: #15803d;
  }

  &.is-bad {
    color: #be123c;
  }
}
</style>
