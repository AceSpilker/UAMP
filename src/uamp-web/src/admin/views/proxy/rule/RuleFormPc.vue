<!-- 新增 / 编辑代理规则的表单（PC，Element Plus）。全部状态与动作来自 useRulePage，本组件只负责排布与展示。 -->
<script setup lang="ts">
import {computed} from 'vue'
import {useI18n} from 'vue-i18n'
import {Delete, Plus} from '@element-plus/icons-vue'
import {useViewProps} from '@/composables/useViewProps'
import {dictLabel} from '@/utils/dict'
import type {RulePageView} from './useRulePage'

const props = defineProps<{state: RulePageView}>()
const {t} = useI18n()
const s = useViewProps(props).state

const modeTip = computed(() =>
  s.form.path_mode === 'strip'
    ? t('proxy.rule.form.modeStripTip')
    : t('proxy.rule.form.modeKeepTip'),
)

/** 目标不在允许网段时的提示：优先用后端给的说明 */
const targetNote = computed(() =>
  s.pathCheck.targetAllowed === false
    ? s.pathCheck.targetMessage || t('proxy.rule.form.targetBad')
    : '',
)

const headerCount = computed(() => s.form.extra_headers.length)
</script>

<template>
  <el-form class="rule-form" label-width="128px" @submit.prevent>
    <div class="rule-form__sec">{{ t('proxy.rule.form.secBasic') }}</div>

    <el-form-item :label="t('proxy.field.app')" required>
      <el-select
        v-model="s.form.application_id"
        class="rule-form__full"
        filterable
        :placeholder="t('proxy.field.appPh')"
      >
        <el-option v-for="a in s.apps" :key="a.id" :label="a.name" :value="a.id" />
      </el-select>
      <div v-if="s.errors.application_id" class="rule-form__err">
        {{ s.errors.application_id }}
      </div>
    </el-form-item>

    <el-form-item :label="t('proxy.field.name')" required>
      <el-input
        v-model="s.form.name"
        :maxlength="50"
        show-word-limit
        :placeholder="t('proxy.rule.form.namePh')"
      />
      <div v-if="s.errors.name" class="rule-form__err">{{ s.errors.name }}</div>
    </el-form-item>

    <el-form-item :label="t('proxy.field.accessPath')" required>
      <el-input
        v-model="s.form.access_path"
        class="rule-form__mono"
        :placeholder="t('proxy.rule.form.pathPh')"
      />
      <div
        v-if="s.pathCheck.message"
        class="rule-form__tip"
        :class="`rule-form__tip--${s.pathCheck.state}`"
      >
        {{ s.pathCheck.message }}
      </div>
      <ul v-if="s.pathCheck.conflicts.length > 0" class="rule-form__conflicts">
        <li v-for="(c, i) in s.pathCheck.conflicts.slice(0, 3)" :key="i">
          <span class="u-mono">{{ c.access_path }}</span>
          <span class="rule-form__conflict-msg">{{ c.message }}</span>
        </li>
      </ul>
      <div v-if="s.errors.access_path" class="rule-form__err">{{ s.errors.access_path }}</div>
    </el-form-item>

    <div class="rule-form__sec">{{ t('proxy.rule.form.secTarget') }}</div>

    <el-form-item :label="t('proxy.field.targetScheme')">
      <el-select v-model="s.form.target_scheme" class="rule-form__scheme">
        <el-option v-for="o in s.schemeOptions" :key="o.value" :label="o.label" :value="o.value" />
      </el-select>
    </el-form-item>

    <el-form-item :label="t('proxy.field.targetHost')" required>
      <el-input
        v-model="s.form.target_host"
        class="rule-form__mono"
        :placeholder="t('proxy.rule.form.hostPh')"
      />
      <div v-if="s.errors.target_host" class="rule-form__err">{{ s.errors.target_host }}</div>
      <div v-if="targetNote" class="rule-form__err">{{ targetNote }}</div>
    </el-form-item>

    <el-form-item :label="t('proxy.field.targetPort')" required>
      <el-input-number
        v-model="s.form.target_port"
        :min="1"
        :max="65535"
        :controls="false"
        class="rule-form__num"
      />
      <div v-if="s.errors.target_port" class="rule-form__err">{{ s.errors.target_port }}</div>
    </el-form-item>

    <el-form-item v-if="s.form.path_mode === 'strip'" :label="t('proxy.field.targetPath')">
      <el-input v-model="s.form.target_path" class="rule-form__mono rule-form__path" />
      <div class="rule-form__hint">{{ t('proxy.rule.form.targetPathTip') }}</div>
      <div v-if="s.errors.target_path" class="rule-form__err">{{ s.errors.target_path }}</div>
    </el-form-item>

    <div class="rule-form__sec">{{ t('proxy.rule.form.secForward') }}</div>

    <el-form-item :label="t('proxy.field.pathMode')">
      <el-radio-group v-model="s.form.path_mode">
        <el-radio value="strip">{{ dictLabel('pathMode', 'strip') }}</el-radio>
        <el-radio value="keep">{{ dictLabel('pathMode', 'keep') }}</el-radio>
      </el-radio-group>
      <div class="rule-form__hint">{{ modeTip }}</div>
    </el-form-item>

    <el-form-item :label="t('proxy.field.websocket')">
      <el-switch v-model="s.form.enable_websocket" />
      <div class="rule-form__hint">{{ t('proxy.rule.form.wsTip') }}</div>
    </el-form-item>

    <el-form-item :label="t('proxy.field.hostHeader')">
      <el-select v-model="s.form.host_header_mode" class="rule-form__scheme">
        <el-option
          v-for="o in s.hostModeOptions"
          :key="o.value"
          :label="o.label"
          :value="o.value"
        />
      </el-select>
    </el-form-item>

    <el-form-item :label="t('proxy.field.cookiePath')">
      <el-switch v-model="s.form.rewrite_cookie_path" />
      <div class="rule-form__hint">{{ t('proxy.rule.form.cookieTip') }}</div>
    </el-form-item>

    <el-form-item :label="t('proxy.field.connectTimeout')">
      <el-input-number
        v-model="s.form.connect_timeout"
        :min="1"
        :max="3600"
        :controls="false"
        class="rule-form__num"
      />
      <div v-if="s.errors.connect_timeout" class="rule-form__err">
        {{ s.errors.connect_timeout }}
      </div>
    </el-form-item>

    <el-form-item :label="t('proxy.field.readTimeout')">
      <el-input-number
        v-model="s.form.read_timeout"
        :min="1"
        :max="3600"
        :controls="false"
        class="rule-form__num"
      />
      <div v-if="s.errors.read_timeout" class="rule-form__err">{{ s.errors.read_timeout }}</div>
    </el-form-item>

    <el-form-item :label="t('proxy.field.sendTimeout')">
      <el-input-number
        v-model="s.form.send_timeout"
        :min="1"
        :max="3600"
        :controls="false"
        class="rule-form__num"
      />
      <div v-if="s.errors.send_timeout" class="rule-form__err">{{ s.errors.send_timeout }}</div>
    </el-form-item>

    <div class="rule-form__sec">
      {{ t('proxy.rule.form.secHeaders') }}
      <span class="rule-form__sec-note">{{
        t('proxy.rule.form.headerLimit', {n: headerCount})
      }}</span>
    </div>

    <div class="rule-form__headers">
      <div v-for="(h, i) in s.form.extra_headers" :key="i" class="rule-form__header">
        <el-input v-model="h.name" :placeholder="t('proxy.field.headerName')" />
        <el-input v-model="h.value" :placeholder="t('proxy.field.headerValue')" />
        <el-button link type="danger" :aria-label="t('common.delete')" @click="s.removeHeader(i)">
          <el-icon><Delete /></el-icon>
        </el-button>
        <div v-if="s.errors[`extra_headers.${i}.name`]" class="rule-form__err">
          {{ s.errors[`extra_headers.${i}.name`] }}
        </div>
        <div v-if="s.errors[`extra_headers.${i}.value`]" class="rule-form__err">
          {{ s.errors[`extra_headers.${i}.value`] }}
        </div>
      </div>
      <div v-if="s.errors.extra_headers" class="rule-form__err">{{ s.errors.extra_headers }}</div>
      <el-button plain :disabled="headerCount >= 20" :icon="Plus" @click="s.addHeader()">
        {{ t('proxy.rule.form.addHeader') }}
      </el-button>
    </div>

    <el-form-item :label="t('proxy.field.active')">
      <el-switch v-model="s.form.is_active" />
    </el-form-item>

    <el-form-item :label="t('proxy.field.remark')">
      <el-input v-model="s.form.remark" type="textarea" :rows="2" :maxlength="200" />
      <div v-if="s.errors.remark" class="rule-form__err">{{ s.errors.remark }}</div>
    </el-form-item>

    <div class="rule-form__precheck">
      <el-button plain size="small" :loading="s.prechecking" @click="s.runPrecheck()">
        {{ t('proxy.rule.form.precheck') }}
      </el-button>
      <span
        v-if="s.precheckText"
        class="rule-form__pre-text"
        :class="s.precheck?.reachable ? 'is-ok' : 'is-bad'"
      >
        {{ s.precheckText }}
      </span>
    </div>
  </el-form>
</template>

<style scoped lang="scss">
.rule-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;

  :deep(.el-form-item) {
    margin-bottom: 14px;
  }

  :deep(.rule-form__mono input) {
    font-family: var(--u-font-mono);
  }

  :deep(.el-select),
  :deep(.el-input) {
    width: 100%;
  }
}

.rule-form__sec {
  display: grid;
  grid-template-columns: max-content max-content;
  align-items: baseline;
  gap: 10px;
  margin: 10px 0 12px;
  padding-left: 2px;
  font-size: 13px;
  font-weight: 700;
  color: var(--u-text-3);
}

.rule-form__sec-note {
  font-weight: 500;
}

.rule-form__full,
.rule-form__scheme {
  width: 100%;
}

.rule-form__scheme {
  max-width: 220px;
}

.rule-form__num {
  width: 140px;
}

.rule-form__path {
  max-width: 220px;
}

.rule-form__hint {
  width: 100%;
  margin-top: 2px;
  font-size: 12px;
  line-height: 1.6;
  color: var(--u-text-3);
}

.rule-form__tip {
  width: 100%;
  margin-top: 2px;
  padding: 5px 10px;
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.6;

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

.rule-form__conflicts {
  width: 100%;
  margin: 4px 0 0;
  padding: 0;
  list-style: none;

  li {
    display: grid;
    grid-template-columns: max-content minmax(0, 1fr);
    align-items: center;
    gap: 8px;
    padding: 4px 8px;
    border-radius: 8px;
    font-size: 12px;
    background: #fff5f5;
  }
}

.rule-form__conflict-msg {
  min-width: 0;
  overflow: hidden;
  color: var(--u-text-2);
  white-space: nowrap;
  text-overflow: ellipsis;
}

.rule-form__err {
  width: 100%;
  margin-top: 2px;
  font-size: 12px;
  color: var(--u-danger);
}

.rule-form__headers {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 8px;
  margin-bottom: 14px;
}

.rule-form__header {
  position: relative;
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.4fr) max-content;
  align-items: center;
  gap: 8px;

  .rule-form__err {
    grid-column: 1 / -1;
    margin-top: 0;
  }
}

.rule-form__precheck {
  display: grid;
  grid-template-columns: max-content minmax(0, 1fr);
  align-items: center;
  gap: 10px;
  padding: 4px 2px 0;
}

.rule-form__pre-text {
  font-size: 12.5px;

  &.is-ok {
    color: #15803d;
  }

  &.is-bad {
    color: #be123c;
  }
}
</style>
