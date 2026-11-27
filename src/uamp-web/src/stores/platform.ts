// 平台公开信息：名称、Logo、默认语言、两项备案号。门户与后台共用，来自 GET /portal/platform/（匿名）。
import {computed, ref} from 'vue'
import {defineStore} from 'pinia'
import {portalApi} from '@/api/portal'
import {i18n, currentLocale} from '@/i18n'
import {errorText} from '@/i18n/errors'
import type {LocaleCode, PlatformInfo} from '@/types'

export const usePlatformStore = defineStore('platform', () => {
  const info = ref<PlatformInfo | null>(null)
  const loaded = ref(false)
  const error = ref<string | null>(null)
  // 进行中的请求：多处同时调用 load() 时只发一次
  let pending: Promise<PlatformInfo> | null = null

  const name = computed(() => info.value?.name ?? '')
  const nameEn = computed(() => info.value?.name_en ?? '')
  /** 按当前语言取平台名称：英文界面优先用英文名称，没有英文名称时显示中文名称 */
  const displayName = computed(() => {
    if (currentLocale() === 'en-US' && nameEn.value) return nameEn.value
    return name.value || i18n.global.t('brand.name')
  })
  /** 侧边导航里用的短名称：全称的第一个词（"UAMP 统一应用管理平台" → "UAMP"） */
  const shortName = computed(() => displayName.value.split(/\s+/)[0] || displayName.value)
  const logo = computed(() => info.value?.logo ?? '')
  const initial = computed(() => Array.from(shortName.value)[0]?.toUpperCase() ?? 'U')
  const defaultLocale = computed<LocaleCode>(() => info.value?.default_locale ?? 'zh-CN')
  const icpNumber = computed(() => info.value?.icp_number ?? '')
  const icpLink = computed(() => info.value?.icp_link ?? '')
  const policeRecordNumber = computed(() => info.value?.police_record_number ?? '')
  const policeRecordUrl = computed(() => info.value?.police_record_url ?? '')

  /** 读取平台信息；成功过一次之后直接返回缓存，失败时清掉缓存下次再试 */
  async function load(): Promise<PlatformInfo> {
    if (loaded.value && info.value) return info.value
    if (!pending) {
      pending = portalApi
        .platform()
        .then((data) => {
          info.value = data
          loaded.value = true
          error.value = null
          return data
        })
        .catch((err: unknown) => {
          error.value = errorText(err)
          throw err
        })
        .finally(() => {
          pending = null
        })
    }
    return pending
  }

  return {
    info,
    loaded,
    error,
    name,
    nameEn,
    displayName,
    shortName,
    logo,
    initial,
    defaultLocale,
    icpNumber,
    icpLink,
    policeRecordNumber,
    policeRecordUrl,
    load,
  }
})
