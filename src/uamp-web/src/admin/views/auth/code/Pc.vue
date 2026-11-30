<!-- 授权码管理（PC 与平板，Element Plus）：ListPage 骨架；生成 / 结果弹窗用居中对话框，编辑用右侧抽屉，
     延期与重新签发是小对话框，会话列表在详情抽屉里。行内操作：编辑、权限、延期与"更多"。 -->
<script setup lang="ts">
import {useI18n} from 'vue-i18n'
import {ArrowDown, Clock, Connection, Plus, Tickets} from '@element-plus/icons-vue'
import ListPage from '@/components/pc/ListPage/ListPage.vue'
import FormDrawer from '@/components/pc/FormDrawer/FormDrawer.vue'
import DetailDrawer from '@/components/pc/DetailDrawer/DetailDrawer.vue'
import CodeRevealDialog from '@/components/pc/CodeRevealDialog/CodeRevealDialog.vue'
import AppTreeSelect from '@/components/pc/AppTreeSelect/AppTreeSelect.vue'
import StatusTag from '@/components/common/StatusTag/StatusTag.vue'
import {formatDateTime, formatDuration} from '@/composables/useLocaleFormat'
import {useViewProps} from '@/composables/useViewProps'
import {statusProps} from '@/utils/dict'
import {normalizeAuthCode} from '@/utils/authCode'
import type {AuthCodePageState} from './useAuthCodeList'
import type {AuthCode, SessionInfo} from '@/types'

defineOptions({inheritAttrs: false})
const props = defineProps<AuthCodePageState>()
const {t} = useI18n()
const state = useViewProps(props)

type RowActionKey = 'reissue' | 'expire' | 'kick' | 'toggle' | 'delete'

interface RowAction {
  key: RowActionKey
  label: string
  danger?: boolean
  divided?: boolean
}

/** "更多"下拉的项：编辑 / 权限 / 延期在行内，其余收进下拉（按权限点过滤） */
function rowMenu(row: AuthCode): RowAction[] {
  const items: RowAction[] = []
  if (state.canReissue) items.push({key: 'reissue', label: t('auth.code.more.reissue')})
  if (state.canExtend) items.push({key: 'expire', label: t('auth.code.more.expire')})
  if (state.canRevoke) items.push({key: 'kick', label: t('auth.code.more.kick')})
  if (state.canEnable)
    items.push({
      key: 'toggle',
      label: t(row.status === 'active' ? 'common.disable' : 'common.enable'),
    })
  if (state.canDelete)
    items.push({key: 'delete', label: t('common.delete'), danger: true, divided: true})
  return items
}

function runRow(key: RowActionKey, row: AuthCode) {
  if (key === 'reissue') state.openReissue(row)
  else if (key === 'expire') void state.expireNow(row)
  else if (key === 'kick') void state.kickAll(row)
  else if (key === 'toggle') void state.toggleActive(row)
  else if (key === 'delete') void state.askDelete(row)
}

/** 有效期至：结束时间空 = 永久有效 */
function validUntil(row: AuthCode): string {
  return row.expire_at ? formatDateTime(row.expire_at) : t('auth.code.validForever')
}

function usagePct(row: AuthCode): number {
  if (!row.max_usage) return 0
  return Math.min(100, Math.round((row.usage_count / row.max_usage) * 100))
}

/** 自定义授权码输入：自动转大写并滤掉字母数字以外的字符 */
function normalizeInput(field: 'custom' | 'reissue') {
  if (field === 'custom') state.genForm.custom = normalizeAuthCode(state.genForm.custom)
  else state.reissueForm.code = normalizeAuthCode(state.reissueForm.code)
}

function onSessStatus(value: string | number | boolean | undefined) {
  state.setSessStatus(value === 'all' ? 'all' : 'active')
}

function endReasonProps(session: SessionInfo) {
  return statusProps('endReason', session.end_reason)
}
</script>

<template>
  <div class="codepage">
    <ListPage
      :rows="state.rows"
      :total="state.total"
      :loading="state.loading"
      :page="state.page"
      :page-size="state.pageSize"
      :action-width="200"
      :error="state.error"
      @update:page="state.page = $event"
      @update:page-size="state.pageSize = $event"
      @search="state.search()"
      @retry="state.reload()"
    >
      <template #search>
        <el-form-item class="span-2">
          <el-input
            v-model="state.query.keyword"
            :placeholder="t('auth.code.searchPlaceholder')"
            clearable
            @keyup.enter="state.search()"
            @clear="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-select
            v-model="state.query.status"
            :placeholder="t('auth.code.statusAll')"
            clearable
            @change="state.search()"
          >
            <el-option
              v-for="o in state.statusOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
        </el-form-item>
        <el-form-item>
          <el-date-picker
            v-model="state.query.start_time"
            type="datetime"
            value-format="YYYY-MM-DD HH:mm:ss"
            :placeholder="t('auth.field.startAt')"
            clearable
            @change="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-date-picker
            v-model="state.query.end_time"
            type="datetime"
            value-format="YYYY-MM-DD HH:mm:ss"
            :placeholder="t('auth.field.endAt')"
            clearable
            @change="state.search()"
          />
        </el-form-item>
        <el-form-item>
          <el-button type="primary" @click="state.search()">{{ t('common.search') }}</el-button>
          <el-button @click="state.reset()">{{ t('common.reset') }}</el-button>
        </el-form-item>
      </template>

      <template #toolbar>
        <span class="codepage__title">
          <b>{{ t('menu.auth.code') }}</b>
          <span class="codepage__total">{{ t('common.total', {n: state.total}) }}</span>
          <el-tag type="success" effect="plain" round size="small">
            {{ t('auth.code.chip.active', {n: state.activeCount}) }}
          </el-tag>
          <el-tag type="warning" effect="plain" round size="small">
            {{ t('auth.code.chip.soon', {n: state.expiringCount}) }}
          </el-tag>
        </span>
        <el-button v-if="state.canCreate" type="primary" :icon="Plus" @click="state.openGenerate()">
          {{ t('auth.code.create') }}
        </el-button>
      </template>

      <el-table-column :label="t('auth.code.col.name')" min-width="150">
        <template #default="{row}">
          <el-tooltip
            :content="`${row.name}${row.remark ? `（${row.remark}）` : ''}`"
            placement="top"
            :show-after="200"
          >
            <span class="cell-lines">
              <b>{{ row.name }}</b>
              <i v-if="row.remark">{{ row.remark }}</i>
            </span>
          </el-tooltip>
        </template>
      </el-table-column>
      <el-table-column :label="t('auth.code.col.code')" min-width="150">
        <template #default="{row}">
          <span class="codepage__code">
            <code class="u-mono">{{ row.code_hint }}</code>
            <el-tag
              v-if="row.kind === 'custom'"
              size="small"
              effect="light"
              round
              class="codepage__tag-custom"
            >
              {{ t('common.status.kind.custom') }}
            </el-tag>
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="t('auth.field.status')" width="96">
        <template #default="{row}">
          <StatusTag v-bind="statusProps('code', row.status)" />
        </template>
      </el-table-column>
      <el-table-column :label="t('auth.code.col.validUntil')" min-width="170" show-overflow-tooltip>
        <template #default="{row}">{{ validUntil(row as AuthCode) }}</template>
      </el-table-column>
      <el-table-column :label="t('auth.code.col.duration')" width="100">
        <template #default="{row}">{{ formatDuration(row.session_duration_minutes) }}</template>
      </el-table-column>
      <el-table-column :label="t('auth.code.col.usage')" min-width="120">
        <template #default="{row}">
          <span class="cell-lines">
            <b>{{ row.usage_count }} / {{ row.max_usage || t('common.unlimited') }}</b>
            <el-progress
              v-if="row.max_usage"
              :percentage="usagePct(row as AuthCode)"
              :show-text="false"
              :stroke-width="6"
              class="codepage__usage"
            />
          </span>
        </template>
      </el-table-column>
      <el-table-column :label="t('auth.code.col.online')" width="120">
        <template #default="{row}">
          <el-button link type="primary" @click="state.openSessions(row as AuthCode)">
            {{ row.online_sessions }} / {{ row.max_concurrent_sessions || t('common.unlimited') }}
          </el-button>
        </template>
      </el-table-column>
      <el-table-column :label="t('app.field.created')" width="150">
        <template #default="{row}">
          <el-tooltip
            :content="`${row.created_by}（${formatDateTime(row.created_at)}）`"
            placement="top"
            :show-after="200"
          >
            <span class="cell-lines">
              <b>{{ row.created_by }}</b>
              <i>{{ formatDateTime(row.created_at) }}</i>
            </span>
          </el-tooltip>
        </template>
      </el-table-column>

      <template #actions="{row}">
        <span class="ops">
          <el-button
            v-if="state.canUpdate"
            link
            type="primary"
            @click="state.openEdit(row as AuthCode)"
          >
            {{ t('common.edit') }}
          </el-button>
          <el-button
            v-if="state.canAssign"
            link
            type="primary"
            @click="state.assignLink(row as AuthCode)"
          >
            {{ t('auth.code.more.perm') }}
          </el-button>
          <el-button
            v-if="state.canExtend"
            link
            type="primary"
            @click="state.openExtend(row as AuthCode)"
          >
            {{ t('auth.code.more.extend') }}
          </el-button>
          <el-dropdown v-if="rowMenu(row as AuthCode).length" trigger="click">
            <el-button link type="primary">
              {{ t('common.more') }}
              <el-icon class="el-icon--right"><ArrowDown /></el-icon>
            </el-button>
            <template #dropdown>
              <el-dropdown-menu>
                <el-dropdown-item
                  v-for="item in rowMenu(row as AuthCode)"
                  :key="item.key"
                  :divided="item.divided"
                  :class="{codepage__danger: item.danger}"
                  @click="runRow(item.key, row as AuthCode)"
                >
                  {{ item.label }}
                </el-dropdown-item>
              </el-dropdown-menu>
            </template>
          </el-dropdown>
        </span>
      </template>
    </ListPage>

    <!-- 生成授权码：居中对话框 -->
    <el-dialog
      v-model="state.genOpen"
      :title="t('auth.code.create')"
      width="640px"
      align-center
      :before-close="state.mayCloseGen"
    >
      <el-form class="cform" label-position="top" @submit.prevent="state.submitGenerate()">
        <div class="cform__sec">{{ t('auth.field.sectionKind') }}</div>
        <el-form-item :label="t('auth.field.kind')">
          <el-radio-group v-model="state.genForm.kind">
            <el-radio-button value="generated">{{
              t('common.status.kind.generated')
            }}</el-radio-button>
            <el-radio-button v-if="state.customEnabled" value="custom">
              {{ t('common.status.kind.custom') }}
            </el-radio-button>
          </el-radio-group>
          <span class="cform__hint">
            {{
              state.genForm.kind === 'generated'
                ? t('auth.field.kindGeneratedHint')
                : t('auth.field.kindCustomHint')
            }}
          </span>
        </el-form-item>
        <template v-if="state.genForm.kind === 'generated'">
          <div class="cform__row">
            <el-form-item :label="t('auth.field.prefix')">
              <el-input
                v-model="state.genForm.prefix"
                :placeholder="state.prefixDefault || 'UAMP'"
                maxlength="8"
                class="u-mono"
              />
            </el-form-item>
            <el-form-item :label="t('auth.field.count')" :error="state.genFieldErrors.count">
              <el-input v-model="state.genForm.count" inputmode="numeric" maxlength="3" />
            </el-form-item>
          </div>
          <p class="cform__hint cform__hint--solo">{{ t('auth.field.countHint') }}</p>
        </template>
        <!-- 自定义授权码输入默认可见：选"自定义"时才参与校验与提交 -->
        <el-form-item :label="t('auth.field.custom')" :error="state.genFieldErrors.custom">
          <el-input
            v-model="state.genForm.custom"
            :placeholder="t('auth.field.customPlaceholder')"
            maxlength="40"
            class="u-mono"
            @input="normalizeInput('custom')"
          />
          <span
            class="cform__hint"
            :class="state.genCustomError ? 'cform__hint--bad' : 'cform__hint--ok'"
          >
            {{ state.genCustomHint }}
          </span>
        </el-form-item>

        <div class="cform__sec">{{ t('auth.field.sectionBasic') }}</div>
        <el-form-item :label="t('auth.field.name')" required :error="state.genFieldErrors.name">
          <el-input
            v-model="state.genForm.name"
            maxlength="128"
            :placeholder="t('auth.code.namePlaceholder')"
          />
        </el-form-item>
        <el-form-item :label="t('auth.field.remark')">
          <el-input v-model="state.genForm.remark" type="textarea" :rows="2" maxlength="255" />
        </el-form-item>

        <div class="cform__sec">{{ t('auth.field.sectionLimits') }}</div>
        <el-form-item :label="t('auth.field.duration')" :error="state.genFieldErrors.customMinutes">
          <el-select v-model="state.genForm.durationPreset" class="cform__duration">
            <el-option
              v-for="o in state.durationOptions"
              :key="o.value"
              :label="o.label"
              :value="o.value"
            />
          </el-select>
          <el-input
            v-if="state.genForm.durationPreset === 0"
            v-model="state.genForm.customMinutes"
            inputmode="numeric"
            maxlength="7"
            class="cform__minutes"
          />
          <span class="cform__hint">{{ t('auth.field.durationHint') }}</span>
        </el-form-item>
        <div class="cform__row">
          <el-form-item :label="t('auth.field.startAt')">
            <el-date-picker
              v-model="state.genForm.start_at"
              type="datetime"
              value-format="YYYY-MM-DD HH:mm:ss"
              :placeholder="t('auth.field.pickTime')"
              clearable
            />
          </el-form-item>
          <el-form-item :label="t('auth.field.expireAt')">
            <el-date-picker
              v-model="state.genForm.expire_at"
              type="datetime"
              value-format="YYYY-MM-DD HH:mm:ss"
              :placeholder="t('auth.field.pickTime')"
              clearable
            />
          </el-form-item>
        </div>
        <div class="cform__row">
          <el-form-item :label="t('auth.field.maxUsage')">
            <el-input v-model="state.genForm.max_usage" inputmode="numeric" maxlength="9" />
            <span class="cform__hint">{{ t('auth.field.zeroUnlimited') }}</span>
          </el-form-item>
          <el-form-item :label="t('auth.field.maxConcurrent')">
            <el-input v-model="state.genForm.max_concurrent" inputmode="numeric" maxlength="9" />
            <span class="cform__hint">{{ t('auth.field.zeroUnlimited') }}</span>
          </el-form-item>
        </div>
        <el-form-item :label="t('auth.field.apps')">
          <AppTreeSelect v-model="state.genForm.app_ids" :groups="state.appGroups" />
        </el-form-item>
        <el-form-item>
          <span class="cform__switch">
            <el-switch v-model="state.genForm.enable_now" />
            <span>{{ t('auth.field.enableNow') }}</span>
          </span>
        </el-form-item>
        <p v-if="state.genError" class="cform__error" role="alert">{{ state.genError }}</p>
      </el-form>
      <template #footer>
        <el-button :disabled="state.genSaving" @click="state.genOpen = false">{{
          t('common.cancel')
        }}</el-button>
        <el-button type="primary" :loading="state.genSaving" @click="state.submitGenerate()">
          {{ t('auth.code.generateNow') }}
        </el-button>
      </template>
    </el-dialog>

    <!-- 结果弹窗：明文只展示一次 -->
    <CodeRevealDialog
      v-model="state.revealOpen"
      :codes="state.revealCodes"
      :kind="state.revealKind"
      :name="state.revealName"
      :valid-until="state.revealValidUntil"
      :concurrent="state.revealConcurrent"
      :duration="state.revealDuration"
      :regenerable="state.revealRegenerable"
      :regenerating="state.revealRegenerating"
      @regenerate="state.regenerate()"
    />

    <!-- 编辑 -->
    <FormDrawer
      v-model="state.editOpen"
      :title="t('auth.code.edit')"
      :saving="state.editSaving"
      :width="520"
      @submit="state.submitEdit()"
    >
      <el-form class="cform" label-position="top" @submit.prevent="state.submitEdit()">
        <el-form-item :label="t('auth.field.name')" required :error="state.editFieldErrors.name">
          <el-input v-model="state.editForm.name" maxlength="128" />
        </el-form-item>
        <el-form-item :label="t('auth.field.remark')">
          <el-input v-model="state.editForm.remark" type="textarea" :rows="2" maxlength="255" />
        </el-form-item>
        <div class="cform__row">
          <el-form-item :label="t('auth.field.startAt')">
            <el-date-picker
              v-model="state.editForm.start_at"
              type="datetime"
              value-format="YYYY-MM-DD HH:mm:ss"
              :placeholder="t('auth.field.pickTime')"
              clearable
            />
          </el-form-item>
          <el-form-item :label="t('auth.field.expireAt')" :error="state.editFieldErrors.expire_at">
            <el-date-picker
              v-model="state.editForm.expire_at"
              type="datetime"
              value-format="YYYY-MM-DD HH:mm:ss"
              :placeholder="t('auth.field.pickTime')"
              clearable
            />
          </el-form-item>
        </div>
        <div class="cform__row">
          <el-form-item :label="t('auth.field.maxUsage')" :error="state.editFieldErrors.max_usage">
            <el-input v-model="state.editForm.max_usage" inputmode="numeric" maxlength="9" />
            <span class="cform__hint">{{ t('auth.field.zeroUnlimited') }}</span>
          </el-form-item>
          <el-form-item
            :label="t('auth.field.maxConcurrent')"
            :error="state.editFieldErrors.max_concurrent"
          >
            <el-input v-model="state.editForm.max_concurrent" inputmode="numeric" maxlength="9" />
            <span class="cform__hint">{{ t('auth.field.zeroUnlimited') }}</span>
          </el-form-item>
        </div>
        <el-form-item
          :label="t('auth.field.durationCustomMinutes')"
          :error="state.editFieldErrors.session_duration_minutes"
        >
          <el-input
            v-model="state.editForm.session_duration_minutes"
            inputmode="numeric"
            maxlength="7"
            class="cform__minutes"
          />
          <span class="cform__hint">{{ t('auth.field.durationEditHint') }}</span>
        </el-form-item>
        <p v-if="state.editError" class="cform__error" role="alert">{{ state.editError }}</p>
      </el-form>
    </FormDrawer>

    <!-- 延期：结束时间改到当前之前即提前失效 -->
    <el-dialog
      v-model="state.extendOpen"
      :title="state.extendTitle"
      width="520px"
      align-center
      class="extend-dialog"
      :before-close="state.mayCloseExtend"
    >
      <p class="cform__hint cform__hint--solo">{{ t('auth.code.extendHint') }}</p>
      <el-date-picker
        v-model="state.extendForm.expire_at"
        type="datetime"
        value-format="YYYY-MM-DD HH:mm:ss"
        :placeholder="t('auth.field.pickTime')"
        clearable
        class="codepage__extend"
      />
      <p v-if="state.extendFieldErrors.expire_at" class="cform__error" role="alert">
        {{ state.extendFieldErrors.expire_at }}
      </p>
      <template #footer>
        <el-button :disabled="state.extendSaving" @click="state.extendOpen = false">
          {{ t('common.cancel') }}
        </el-button>
        <el-button type="primary" :loading="state.extendSaving" @click="state.submitExtend()">
          {{ t('common.save') }}
        </el-button>
      </template>
    </el-dialog>

    <!-- 重新签发 -->
    <el-dialog
      v-model="state.reissueOpen"
      :title="t('auth.code.reissueTitle')"
      width="440px"
      align-center
      :before-close="state.mayCloseReissue"
    >
      <el-form class="cform" label-position="top" @submit.prevent="state.submitReissue()">
        <el-form-item :label="t('auth.field.kind')">
          <el-radio-group v-model="state.reissueForm.kind">
            <el-radio-button value="generated">{{
              t('common.status.kind.generated')
            }}</el-radio-button>
            <el-radio-button value="custom">{{ t('common.status.kind.custom') }}</el-radio-button>
          </el-radio-group>
        </el-form-item>
        <el-form-item
          v-if="state.reissueForm.kind === 'custom'"
          :label="t('auth.field.custom')"
          :error="state.reissueFieldErrors.code"
        >
          <el-input
            v-model="state.reissueForm.code"
            :placeholder="t('auth.field.customPlaceholder')"
            maxlength="40"
            class="u-mono"
            @input="normalizeInput('reissue')"
          />
          <span
            v-if="!state.reissueFieldErrors.code"
            class="cform__hint"
            :class="state.reissueCustomError ? 'cform__hint--bad' : 'cform__hint--ok'"
          >
            {{
              state.reissueCustomError ? t(state.reissueCustomError) : t('auth.code.customOkShort')
            }}
          </span>
        </el-form-item>
        <p class="cform__hint cform__hint--solo">{{ t('auth.code.reissueHint') }}</p>
        <p v-if="state.reissueError" class="cform__error" role="alert">{{ state.reissueError }}</p>
      </el-form>
      <template #footer>
        <el-button :disabled="state.reissueSaving" @click="state.reissueOpen = false">
          {{ t('common.cancel') }}
        </el-button>
        <el-button type="primary" :loading="state.reissueSaving" @click="state.submitReissue()">
          {{ t('auth.code.reissueNow') }}
        </el-button>
      </template>
    </el-dialog>

    <!-- 会话列表 -->
    <DetailDrawer
      v-model="state.sessOpen"
      :title="t('auth.code.sessions')"
      :subtitle="state.sessCode?.name"
      :width="760"
    >
      <div class="csess">
        <!-- 顶部统计卡：在线 / 最近已结束 / 总记录，一眼看清规模 -->
        <div class="csess__stats">
          <div class="csess__stat csess__stat--ok">
            <span class="csess__stat-ico" aria-hidden="true">
              <el-icon><Connection /></el-icon>
            </span>
            <div class="csess__stat-main">
              <b>{{ state.sessRows.filter((r) => r.status === 'active').length }}</b>
              <i>{{ t('auth.code.sessActive') }}</i>
            </div>
          </div>
          <div class="csess__stat csess__stat--muted">
            <span class="csess__stat-ico" aria-hidden="true">
              <el-icon><Clock /></el-icon>
            </span>
            <div class="csess__stat-main">
              <b>{{ state.sessRows.filter((r) => r.status !== 'active').length }}</b>
              <i>{{ t('auth.code.sessAll') }}</i>
            </div>
          </div>
          <div class="csess__stat csess__stat--total">
            <span class="csess__stat-ico" aria-hidden="true">
              <el-icon><Tickets /></el-icon>
            </span>
            <div class="csess__stat-main">
              <b>{{ state.sessRows.length }}</b>
              <i>{{ t('common.total', {n: state.sessRows.length}) }}</i>
            </div>
          </div>
        </div>

        <div class="csess__bar">
          <el-radio-group :model-value="state.sessStatus" @change="onSessStatus">
            <el-radio-button value="active">{{ t('auth.code.sessActive') }}</el-radio-button>
            <el-radio-button value="all">{{ t('auth.code.sessAll') }}</el-radio-button>
          </el-radio-group>
        </div>

        <div v-if="state.sessError" class="csess__error" role="alert">
          <span>{{ state.sessError }}</span>
          <el-button size="small" @click="state.setSessStatus(state.sessStatus)">
            {{ t('common.retry') }}
          </el-button>
        </div>

        <el-table
          v-else
          v-loading="state.sessLoading"
          :data="state.sessRows"
          :empty-text="t('common.noData')"
          max-height="520"
        >
          <el-table-column :label="t('auth.code.col.ip')" width="120" show-overflow-tooltip>
            <template #default="{row}">
              <code class="u-mono">{{ row.ip }}</code>
            </template>
          </el-table-column>
          <el-table-column :label="t('auth.code.col.device')" min-width="160" show-overflow-tooltip>
            <template #default="{row}">
              <el-tooltip
                v-if="row.user_agent"
                :content="row.user_agent"
                placement="top"
                :show-after="200"
              >
                <span>{{ row.device }}</span>
              </el-tooltip>
              <span v-else>{{ row.device }}</span>
            </template>
          </el-table-column>
          <el-table-column :label="t('auth.code.col.loginAt')" width="165" show-overflow-tooltip>
            <template #default="{row}">{{ formatDateTime(row.created_at) }}</template>
          </el-table-column>
          <el-table-column :label="t('auth.code.col.lastSeen')" width="165" show-overflow-tooltip>
            <template #default="{row}">{{ formatDateTime(row.last_seen_at) }}</template>
          </el-table-column>
          <el-table-column :label="t('auth.code.col.expiresAt')" width="165" show-overflow-tooltip>
            <template #default="{row}">{{ formatDateTime(row.expires_at) }}</template>
          </el-table-column>
          <el-table-column :label="t('auth.code.col.endReason')" width="130">
            <template #default="{row}">
              <StatusTag v-if="row.end_reason" v-bind="endReasonProps(row as SessionInfo)" />
              <span v-else>—</span>
            </template>
          </el-table-column>
          <el-table-column
            v-if="state.canRevoke"
            :label="t('common.actions')"
            width="100"
            fixed="right"
          >
            <template #default="{row}">
              <el-button
                v-if="row.status === 'active'"
                link
                type="danger"
                @click="state.revokeOne(row as SessionInfo)"
              >
                {{ t('auth.code.kickNow') }}
              </el-button>
            </template>
          </el-table-column>
        </el-table>
      </div>
    </DetailDrawer>
  </div>
</template>

<style scoped lang="scss">
.codepage {
  &__title {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 10px;

    > b {
      font-size: 15px;
      font-weight: 700;
    }
  }

  &__total {
    font-size: 12.5px;
    color: var(--u-text-3);
  }

  &__code {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    justify-content: start;
    gap: 6px;
  }

  &__tag-custom {
    color: #b45309;
    background: #fef3c7;
    border-color: #fde68a;
  }

  &__usage {
    width: 84px;
  }

  &__danger {
    color: var(--u-danger);
  }

  &__extend {
    display: block;
    width: 100%;
    margin-top: 8px;
  }
}

.cell-lines {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  min-width: 0;
  gap: 2px;

  b {
    overflow: hidden;
    font-size: 13.5px;
    font-weight: 650;
    line-height: 1.3;
    white-space: nowrap;
    text-overflow: ellipsis;
  }

  i {
    overflow: hidden;
    font-size: 11.5px;
    font-style: normal;
    line-height: 1.3;
    color: var(--u-text-3);
    white-space: nowrap;
    text-overflow: ellipsis;
  }
}

.ops {
  display: inline-grid;
  grid-auto-flow: column;
  grid-auto-columns: max-content;
  align-items: center;
  justify-content: start;
  gap: 4px;

  :deep(.el-button + .el-button) {
    margin-left: 0;
  }
}

.cform {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 2px;

  &__sec {
    margin: 10px 0 4px;
    padding: 6px 10px;
    border-radius: 8px;
    font-size: 13px;
    font-weight: 700;
    color: #4338ca;
    background: linear-gradient(90deg, #eef0ff, #f6ecff);
  }

  &__row {
    display: grid;
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 12px;
  }

  &__hint {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 6px;
    font-size: 12px;
    line-height: 1.6;
    color: var(--u-text-3);

    &--solo {
      display: block;
      margin: -6px 0 8px;
    }

    &--ok {
      color: #15803d;
    }

    &--bad {
      color: #be123c;
    }
  }

  &__duration {
    width: 160px;
  }

  &__minutes {
    width: 120px;
  }

  &__switch {
    display: inline-grid;
    grid-auto-flow: column;
    grid-auto-columns: max-content;
    align-items: center;
    gap: 8px;
    font-size: 13px;
    color: var(--u-text-2);
  }

  &__error {
    margin: 8px 0 0;
    font-size: 13px;
    color: var(--u-danger);
  }
}

.csess {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  align-content: start; // 内容顶对齐：不被抽屉的撑满布局拉高
  gap: 14px;

  &__stats {
    display: grid;
    grid-template-columns: repeat(3, minmax(0, 1fr));
    gap: 10px;
  }

  // 统计卡：图标色块 + 数字 + 标签，横排紧凑
  &__stat {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
    align-items: center;
    gap: 12px;
    padding: 12px 14px;
    border: 1px solid #e6e9f7;
    border-radius: 12px;
    background: #fbfcff;

    &-ico {
      display: inline-grid;
      place-content: center;
      width: 38px;
      height: 38px;
      border-radius: 10px;
      color: #fff;
      font-size: 18px;
      background: linear-gradient(150deg, #818cf8, #4f46e5);
    }

    &--ok &-ico {
      background: linear-gradient(150deg, #34d399, #059669);
    }

    &--muted &-ico {
      background: linear-gradient(150deg, #cbd5e1, #64748b);
    }

    &-main {
      display: grid;
      min-width: 0;

      b {
        font-size: 18px;
        font-weight: 800;
        line-height: 1.2;
        color: #1f2437;
        font-variant-numeric: tabular-nums;
      }

      i {
        overflow: hidden;
        font-style: normal;
        font-size: 12px;
        color: var(--u-text-3);
        white-space: nowrap;
        text-overflow: ellipsis;
      }
    }
  }

  &__bar {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 10px;
  }

  &__error {
    display: grid;
    grid-template-columns: minmax(0, 1fr) max-content;
    align-items: center;
    gap: 12px;
    padding: 12px;
    border: 1px solid #fbc9d3;
    border-radius: 12px;
    font-size: 13px;
    color: #be123c;
    background: #fff3f4;
  }
}
</style>
