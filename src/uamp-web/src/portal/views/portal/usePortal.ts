// 门户首页的全部逻辑：应用菜单的加载与搜索过滤、"无权访问"提示、自动续期。
// 由 index.vue 持有，窗口跨过断点、两份视图互换时搜索关键字不丢。
import {computed, onMounted, ref, toRef, type ComputedRef, type Ref} from 'vue'
import {useRoute, useRouter} from 'vue-router'
import {formatDuration, formatSpan} from '@/composables/useLocaleFormat'
import {useAutoRenew} from '@/portal/composables/useAutoRenew'
import {matchesKeyword, usePortalSearch} from '@/portal/composables/usePortalSearch'
import {usePortalSessionStore} from '@/portal/stores/session'
import type {PortalMenuGroup} from '@/types'

export interface PortalPageState {
  /** 搜索关键字（PC 视图的搜索框与手机外壳上固定的搜索栏共用） */
  keyword: Ref<string>
  /** 按关键字过滤后的分组；没有匹配应用的分组不出现 */
  groups: ComputedRef<PortalMenuGroup[]>
  /** 当前授权码的名称 */
  name: ComputedRef<string>
  /** 可访问的应用数 */
  appCount: ComputedRef<number>
  /** 会话时长（"7 天"） */
  durationText: ComputedRef<string>
  /** 会话剩余时间（"7 天 6 小时"，精确到小时） */
  remainingText: ComputedRef<string>
  /** 剩余不足 5 分钟（剩余时间 pill 变警示色） */
  expiringSoon: ComputedRef<boolean>
  /** 应用菜单还在加载 */
  menuLoading: Ref<boolean>
  /** 应用菜单加载失败的提示 */
  menuError: Ref<string | null>
  /** 当前授权码没有任何可访问的应用 */
  isEmpty: ComputedRef<boolean>
  /** 有应用，但关键字过滤后一个都不剩 */
  noMatch: ComputedRef<boolean>
  /** 从应用那边被送回来的：没有访问该应用的权限 */
  forbidden: Ref<boolean>
  /** 重新加载应用菜单 */
  reloadMenu: () => Promise<void>
}

export function usePortal(): PortalPageState {
  const store = usePortalSessionStore()
  const route = useRoute()
  const router = useRouter()
  const {keyword} = usePortalSearch()
  const forbidden = ref(false)

  // 页面在前台且有操作时每 60 秒自动续期一次
  useAutoRenew()

  const groups = computed(() =>
    store.groups
      .map((group) => ({
        ...group,
        apps: group.apps.filter((app) => matchesKeyword(app, keyword.value)),
      }))
      .filter((group) => group.apps.length > 0),
  )
  const isEmpty = computed(() => store.menuLoaded && store.groups.length === 0)
  const noMatch = computed(
    () => keyword.value.trim() !== '' && !isEmpty.value && groups.value.length === 0,
  )
  const durationText = computed(() => formatDuration(store.session?.duration_minutes))

  async function reloadMenu() {
    await store.loadMenu(true)
  }

  onMounted(() => {
    // 应用菜单只来自服务端；加载过一次就不再重复请求
    void store.loadMenu()
    if (route.query.forbidden === undefined) return
    // 被代理的应用拒绝访问时，Nginx 把用户送回 /portal?forbidden=<原始地址>；提示只显示这一次
    forbidden.value = true
    const query = {...route.query}
    delete query.forbidden
    void router.replace({path: route.path, query})
  })

  return {
    keyword,
    groups,
    name: computed(() => store.name),
    appCount: computed(() => store.appCount),
    durationText,
    remainingText: computed(() => formatSpan(store.remainingMs)),
    expiringSoon: computed(() => store.expiringSoon),
    menuLoading: toRef(store, 'menuLoading'),
    menuError: toRef(store, 'menuError'),
    isEmpty,
    noMatch,
    forbidden,
    reloadMenu,
  }
}
