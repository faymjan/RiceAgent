<template>
  <aside class="global-sidebar" :class="{ 'global-sidebar--drawer-open': drawerOpen, 'global-sidebar--assistant-baseline': activeKey === 'assistant', 'global-sidebar--product': activeKey === 'tools' }" aria-label="全局导航">
    <div class="global-sidebar__brand-row">
      <RouterLink :to="{ name: ROUTE_NAMES.assistant }" class="global-sidebar__brand" aria-label="Rice Agent 智能助手">
        <span class="global-sidebar__mark" aria-hidden="true"><Sprout :size="20" :stroke-width="2" /></span>
        <span class="global-sidebar__brand-copy"><strong>Rice Agent</strong><small>水稻智慧生产智能体</small></span>
      </RouterLink>
      <AppIconButton class="global-sidebar__drawer-close" variant="ghost" size="small" label="关闭全局导航" @click="emit('close-drawer')">
        <X :size="18" aria-hidden="true" />
      </AppIconButton>
    </div>

    <nav id="primary-navigation" class="global-sidebar__nav" aria-label="主要导航">
      <RouterLink
        v-for="item in visibleItems"
        :key="item.key"
        :to="{ name: item.routeName }"
        class="global-sidebar__link"
        :class="{ 'global-sidebar__link--active': activeKey === item.key }"
        :aria-current="activeKey === item.key ? 'page' : undefined"
        @click="emit('close-drawer')"
      >
        <component :is="icons[item.key]" :size="19" :stroke-width="1.8" aria-hidden="true" />
        <span class="global-sidebar__link-label">{{ item.label }}</span>
      </RouterLink>
    </nav>

    <section class="global-sidebar__secondary" aria-label="模块导航">
      <template v-if="activeKey === 'assistant'">
        <div class="global-sidebar__assistant-tools">
          <button type="button" class="global-sidebar__new" @click="createConversation">
            <MessageSquarePlus :size="18" aria-hidden="true" />
            <span>新建对话</span>
          </button>
          <label class="global-sidebar__search">
            <Search :size="16" aria-hidden="true" />
            <span class="sr-only">搜索对话</span>
            <input v-model.trim="searchQuery" type="search" placeholder="搜索对话" />
          </label>
        </div>
        <section class="global-sidebar__history" aria-labelledby="recent-conversations-title">
          <h2 id="recent-conversations-title">最近对话</h2>
          <p v-if="!filteredSummaries.length" class="global-sidebar__history-empty">
            {{ searchQuery ? '没有匹配的对话' : '开始第一次对话后，会显示在这里。' }}
          </p>
          <div v-for="group in conversationGroups" :key="group.label" class="global-sidebar__history-group">
            <h3>{{ group.label }}</h3>
            <button
              v-for="conversation in group.items"
              :key="conversation.id"
              type="button"
              class="global-sidebar__conversation"
              :class="{ 'global-sidebar__conversation--active': conversation.id === activeConversationId }"
              :aria-current="conversation.id === activeConversationId ? 'true' : undefined"
              @click="selectConversation(conversation.id)"
            >
              <MessageSquare :size="15" aria-hidden="true" />
              <span>{{ conversation.title || '新对话' }}</span>
              <time :datetime="conversation.updatedAt">{{ timeLabel(conversation.updatedAt) }}</time>
            </button>
          </div>
        </section>
      </template>

      <section v-else-if="activeKey === 'farms'" class="global-sidebar__module" aria-labelledby="farm-navigation-title">
        <h2 id="farm-navigation-title">农田导航</h2>
        <div class="global-sidebar__module-group">
          <h3>最近访问</h3>
          <p v-if="!authorizedFields.length" class="global-sidebar__module-empty">暂无可展示农田</p>
          <RouterLink
            v-for="field in authorizedFields.slice(0, 3)"
            :key="field.field_id"
            :to="{ name: ROUTE_NAMES.fieldDetail, params: { fieldId: field.field_id } }"
            class="global-sidebar__module-row"
            :class="{ 'global-sidebar__module-row--active': route.params.fieldId === field.field_id }"
            @click="emit('close-drawer')"
          >
            <Sprout :size="16" aria-hidden="true" />
            <span><strong>{{ field.field_name }}</strong><small>{{ seasonForField(field.field_id) }}</small></span>
          </RouterLink>
        </div>
        <div class="global-sidebar__module-group">
          <h3>农场分组</h3>
          <p v-if="!authorizedFarms.length" class="global-sidebar__module-empty">当前没有可展示对象</p>
          <RouterLink
            v-for="farm in authorizedFarms.slice(0, 3)"
            :key="farm.farm_id"
            :to="{ name: ROUTE_NAMES.farms }"
            class="global-sidebar__module-row"
            :class="{ 'global-sidebar__module-row--active': route.name === ROUTE_NAMES.farms && currentFarm?.farm_id === farm.farm_id }"
            @click="emit('close-drawer')"
          >
            <MapPinned :size="16" aria-hidden="true" />
            <span><strong>{{ farm.farm_name }}</strong><small>{{ farm.region_name || '区域信息未提供' }}</small></span>
          </RouterLink>
        </div>
        <div class="global-sidebar__module-group">
          <h3>当前生产季</h3>
          <div class="global-sidebar__module-row global-sidebar__module-row--static">
            <CalendarDays :size="16" aria-hidden="true" />
            <span><strong>{{ currentSeason?.season_name || '生产季未提供' }}</strong><small>{{ currentField?.field_name || '尚未选择田块' }}</small></span>
          </div>
        </div>
      </section>

      <section v-else-if="activeKey === 'outcomes'" class="global-sidebar__module" aria-labelledby="outcome-navigation-title">
        <h2 id="outcome-navigation-title">任务与成果</h2>
        <div class="global-sidebar__module-group">
          <h3>浏览</h3>
          <RouterLink :to="{ name: ROUTE_NAMES.results }" class="global-sidebar__module-row" :class="{ 'global-sidebar__module-row--active': isResultRoute }" @click="emit('close-drawer')">
            <ChartNoAxesCombined :size="16" aria-hidden="true" />
            <span><strong>成果</strong><small>默认查看可阅读成果</small></span>
          </RouterLink>
          <RouterLink :to="{ name: ROUTE_NAMES.tasks }" class="global-sidebar__module-row" :class="{ 'global-sidebar__module-row--active': isTaskRoute }" @click="emit('close-drawer')">
            <Clock3 :size="16" aria-hidden="true" />
            <span><strong>任务记录</strong><small>查看处理过程</small></span>
          </RouterLink>
        </div>
        <div class="global-sidebar__module-group">
          <h3>当前范围</h3>
          <div class="global-sidebar__module-row global-sidebar__module-row--static">
            <Sprout :size="16" aria-hidden="true" />
            <span><strong>{{ currentField?.field_name || '尚未选择田块' }}</strong><small>{{ currentSeason?.season_name || '生产季未提供' }}</small></span>
          </div>
        </div>
      </section>

      <section v-else-if="activeKey === 'tools'" class="global-sidebar__module" aria-labelledby="tool-navigation-title">
        <h2 id="tool-navigation-title">专业工具</h2>
        <div v-for="group in toolGroups" :key="group.label" class="global-sidebar__module-group">
          <h3>{{ group.label }}</h3>
          <RouterLink
            v-for="tool in group.items"
            :key="tool.routeName"
            :to="{ name: tool.routeName }"
            class="global-sidebar__module-row"
            :class="{ 'global-sidebar__module-row--active': route.name === tool.routeName }"
            @click="emit('close-drawer')"
          >
            <Wrench :size="16" aria-hidden="true" />
            <span><strong>{{ tool.label }}</strong><small>{{ tool.meta }}</small></span>
          </RouterLink>
        </div>
      </section>
      <section v-else-if="route.name === ROUTE_NAMES.admin" class="global-sidebar__module" aria-labelledby="admin-navigation-title">
        <h2 id="admin-navigation-title">管理</h2>
        <div class="global-sidebar__module-group">
          <h3>知识与来源</h3>
          <RouterLink :to="{ name: ROUTE_NAMES.admin }" class="global-sidebar__module-row global-sidebar__module-row--active" @click="emit('close-drawer')">
            <Settings :size="16" aria-hidden="true" />
            <span><strong>知识与来源</strong><small>来源治理</small></span>
          </RouterLink>
        </div>
      </section>
    </section>

    <div class="global-sidebar__footer">
      <details class="global-sidebar__user-menu">
        <summary aria-label="打开用户菜单">
          <UserRound :size="20" aria-hidden="true" />
          <span class="global-sidebar__identity">
            <strong>{{ currentUser?.name || '当前用户' }}</strong>
            <small>{{ currentFarm?.farm_name || '当前组织' }}</small>
          </span>
          <ChevronUp class="global-sidebar__user-chevron" :size="16" aria-hidden="true" />
        </summary>
        <div class="global-sidebar__user-popover" role="menu" aria-label="用户操作">
          <div class="global-sidebar__user-summary">
            <strong>{{ currentUser?.name || '当前用户' }}</strong>
            <small>{{ currentFarm?.farm_name || '当前组织' }}</small>
          </div>
          <button v-if="canUseExpert" type="button" role="menuitemcheckbox" :aria-checked="expertMode.enabled.value" @click="expertMode.toggle">
            <SlidersHorizontal :size="18" aria-hidden="true" />
            <span>专业模式 · {{ expertMode.enabled.value ? '已开启' : '已关闭' }}</span>
          </button>
          <RouterLink v-if="canAccessAdmin" :to="{ name: ROUTE_NAMES.admin }" role="menuitem">
            <Settings :size="18" aria-hidden="true" />
            <span>管理</span>
          </RouterLink>
          <button type="button" role="menuitem" aria-label="退出登录" @click="handleLogout">
            <LogOut :size="18" aria-hidden="true" />
            <span>退出登录</span>
          </button>
        </div>
      </details>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import {
  Bot,
  CalendarDays,
  ChartNoAxesCombined,
  ChevronUp,
  Clock3,
  LogOut,
  MapPinned,
  MessageSquare,
  MessageSquarePlus,
  Search,
  Settings,
  SlidersHorizontal,
  Sprout,
  UserRound,
  Wrench,
  X,
} from '@lucide/vue'
import { AppIconButton } from '@/design'
import { activeNavigationForProductArea, VISIBLE_PRIMARY_NAVIGATION } from './navigationModel'
import { hasAccessibleAdminCapability } from '@/presentation/config/adminCapabilities'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useAuthStore } from '@/stores/auth'
import { useConversationStore } from '@/stores/conversation'
import { useContextStore } from '@/stores/context'
import { useExpertMode } from '@/presentation/composables/useExpertMode'

withDefaults(defineProps<{ drawerOpen?: boolean }>(), { drawerOpen: false })
const emit = defineEmits<{ (event: 'close-drawer'): void }>()

const route = useRoute()
const router = useRouter()
const authStore = useAuthStore()
const conversationStore = useConversationStore()
const contextStore = useContextStore()
const { currentUser, authContext } = storeToRefs(authStore)
const { summaries, activeConversationId } = storeToRefs(conversationStore)
const { authorizedFarms, authorizedFields, authorizedSeasons, currentFarm, currentField, currentSeason } = storeToRefs(contextStore)
const expertMode = useExpertMode()
const searchQuery = ref('')
const activeKey = computed(() => activeNavigationForProductArea(route.meta.productArea))
const isResultRoute = computed(() => route.name === ROUTE_NAMES.results || route.name === ROUTE_NAMES.resultDetail)
const isTaskRoute = computed(() => route.name === ROUTE_NAMES.tasks || route.name === ROUTE_NAMES.taskDetail)
const canUseExpert = computed(() => Boolean(authContext.value?.ui_capabilities.can_create_algorithm_tasks))
const canAccessAdmin = computed(() => hasAccessibleAdminCapability(authContext.value?.ui_capabilities))
const visibleItems = VISIBLE_PRIMARY_NAVIGATION
const icons = { assistant: Bot, farms: Sprout, outcomes: ChartNoAxesCombined, tools: Wrench }
const toolGroups = [
  { label: '栽培规划', items: [{ routeName: ROUTE_NAMES.expertCultivation, label: '栽培方案', meta: '规划型' }] },
  { label: '生育预测', items: [{ routeName: ROUTE_NAMES.expertPhenology, label: '生育期预测', meta: '预测型' }] },
  { label: '空间追肥', items: [
    { routeName: ROUTE_NAMES.expertRgb, label: 'RGB 追肥', meta: '空间处方' },
    { routeName: ROUTE_NAMES.expertMultispectral, label: '多光谱追肥', meta: '波段待确认' },
    { routeName: ROUTE_NAMES.expertSatellite, label: '卫星追肥', meta: '空间处方' },
  ] },
] as const

const filteredSummaries = computed(() => {
  const needle = searchQuery.value.toLocaleLowerCase('zh-CN')
  return summaries.value
    .filter(item => !item.archived && (!needle || item.title.toLocaleLowerCase('zh-CN').includes(needle)))
    .slice()
    .sort((a, b) => Number(b.pinned) - Number(a.pinned) || b.updatedAt.localeCompare(a.updatedAt))
})

const conversationGroups = computed(() => {
  const today = new Date()
  today.setHours(0, 0, 0, 0)
  const yesterday = new Date(today)
  yesterday.setDate(yesterday.getDate() - 1)
  const groups = [
    { label: '今天', items: filteredSummaries.value.filter(item => new Date(item.updatedAt) >= today) },
    { label: '昨天', items: filteredSummaries.value.filter(item => new Date(item.updatedAt) >= yesterday && new Date(item.updatedAt) < today) },
    { label: '更早', items: filteredSummaries.value.filter(item => new Date(item.updatedAt) < yesterday) },
  ]
  return groups.filter(group => group.items.length)
})

function timeLabel(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '' : date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', hour12: false })
}

function seasonForField(fieldId: string) {
  const season = authorizedSeasons.value.find(item => item.field_id === fieldId)
  return season?.season_name || (season?.year ? `${season.year} 生产季` : '生产季未提供')
}

function createConversation() {
  conversationStore.createNewConversation()
  emit('close-drawer')
}

function selectConversation(id: string) {
  conversationStore.selectConversation(id)
  emit('close-drawer')
}

async function handleLogout() {
  await authStore.logoutCurrentSession()
  await router.replace({ name: ROUTE_NAMES.login }).catch(() => undefined)
}
</script>

<style scoped>
.global-sidebar {
  background: linear-gradient(180deg, color-mix(in srgb, var(--v2-color-sidebar-surface) 78%, white) 0%, var(--v2-color-sidebar-surface) 54%, color-mix(in srgb, var(--v2-color-sidebar-surface) 86%, var(--v2-color-workspace-assistant)) 100%);
  border-right: var(--v2-divider);
  color: var(--v2-color-text-primary);
  display: flex;
  flex: 0 0 var(--v2-navigation-expanded);
  flex-direction: column;
  font-family: var(--v2-font-family-sans);
  height: 100dvh;
  min-width: 0;
  padding: var(--v2-space-4);
  position: sticky;
  top: 0;
  width: var(--v2-navigation-expanded);
  z-index: var(--v2-z-navigation);
}
.global-sidebar:not(.global-sidebar--assistant-baseline) { box-shadow: inset -1px 0 0 color-mix(in srgb, var(--v2-color-border-strong) 58%, transparent); }
.global-sidebar__brand-row { align-items: center; display: flex; justify-content: space-between; min-height: var(--v2-control-lg); }
.global-sidebar:not(.global-sidebar--assistant-baseline) .global-sidebar__brand-row { background: color-mix(in srgb, var(--v2-color-interactive-surface) 52%, transparent); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); padding: var(--v2-space-2); }
.global-sidebar__brand { align-items: center; color: inherit; display: flex; gap: var(--v2-space-3); min-width: 0; text-decoration: none; }
.global-sidebar__mark { align-items: center; background: linear-gradient(145deg, var(--v2-color-brand-primary), var(--v2-color-brand-hover) 48%, var(--v2-color-data-strong)); border-radius: var(--v2-radius-surface); box-shadow: var(--v2-shadow-raised); color: var(--v2-color-text-inverse); display: inline-flex; flex: 0 0 var(--v2-control-md); height: var(--v2-control-md); justify-content: center; }
.global-sidebar__brand-copy, .global-sidebar__identity { display: grid; min-width: 0; }
.global-sidebar__brand-copy strong { font: 650 var(--v2-type-body-large-size)/var(--v2-type-body-large-line-height) var(--v2-font-family-sans); letter-spacing: -.01em; }
.global-sidebar__identity strong { font: 600 var(--v2-type-label-size)/var(--v2-type-label-line-height) var(--v2-font-family-sans); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.global-sidebar small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.global-sidebar__drawer-close { display: none; }
.global-sidebar__assistant-tools { display: grid; gap: var(--v2-space-2); margin-bottom: var(--v2-space-4); }
.global-sidebar__new { align-items: center; background: var(--v2-color-brand-pale); border: 1px solid color-mix(in srgb, var(--v2-color-brand-primary) 34%, var(--v2-color-border-subtle)); border-radius: var(--v2-radius-control); color: var(--v2-color-brand-active); display: flex; font: 600 var(--v2-type-label-size)/var(--v2-type-label-line-height) var(--v2-font-family-sans); gap: var(--v2-space-2); justify-content: center; min-height: var(--v2-control-md); padding: 0 var(--v2-space-3); }
.global-sidebar__new:hover { background: var(--v2-color-selected-surface); border-color: var(--v2-color-brand-primary); }
.global-sidebar__search { align-items: center; background: var(--v2-color-bg-surface-secondary); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-tertiary); display: flex; gap: var(--v2-space-2); min-height: var(--v2-control-md); padding: 0 var(--v2-space-3); }
.global-sidebar__search input { background: transparent; border: 0; color: var(--v2-color-text-primary); font: var(--v2-type-body); min-width: 0; outline: 0; width: 100%; }
.global-sidebar__search input::placeholder { color: var(--v2-color-text-tertiary); }
.global-sidebar__search:focus-within { border-color: var(--v2-color-brand-primary); box-shadow: var(--app-focus-ring); }
.global-sidebar__nav { border-bottom: var(--v2-divider); display: grid; gap: var(--v2-space-1); margin-top: var(--v2-space-4); padding-bottom: var(--v2-space-4); }
.global-sidebar:not(.global-sidebar--assistant-baseline) .global-sidebar__nav { background: color-mix(in srgb, var(--v2-color-navigation-surface) 78%, transparent); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); margin-top: var(--v2-space-3); padding: var(--v2-space-2); }
.global-sidebar__link { align-items: center; border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: flex; font: var(--v2-type-label); gap: var(--v2-space-3); min-height: var(--v2-touch-target-min); padding: 0 var(--v2-space-3); position: relative; text-decoration: none; }
.global-sidebar__link:hover { background: var(--v2-color-bg-surface-secondary); color: var(--v2-color-text-primary); }
.global-sidebar__link--active { background: linear-gradient(90deg, var(--v2-color-selected-surface), color-mix(in srgb, var(--v2-color-selected-surface) 60%, transparent)); color: var(--v2-color-data-strong); font-weight: 600; }
.global-sidebar__link--active::before { background: linear-gradient(180deg, var(--v2-color-data-strong), var(--v2-color-brand-primary)); border-radius: var(--v2-radius-pill); content: ''; height: 24px; left: 0; position: absolute; width: 2px; }
.global-sidebar__secondary { flex: 1; min-height: 0; overflow-y: auto; padding: var(--v2-space-4) 0; scrollbar-color: color-mix(in srgb, var(--v2-color-text-tertiary) 24%, transparent) transparent; scrollbar-width: thin; }
.global-sidebar:not(.global-sidebar--assistant-baseline) .global-sidebar__secondary { background: color-mix(in srgb, var(--v2-color-group-surface) 58%, transparent); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); margin-top: var(--v2-space-3); padding: var(--v2-space-4) var(--v2-space-2); }
.global-sidebar__history { display: flex; flex-direction: column; min-height: 0; }
.global-sidebar__history > h2 { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); margin: 0 0 var(--v2-space-3); padding: 0 var(--v2-space-3); }
.global-sidebar__history-group { display: grid; gap: var(--v2-space-1); margin-bottom: var(--v2-space-3); }
.global-sidebar__history-group h3 { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); margin: 0; padding: var(--v2-space-1) var(--v2-space-3); }
.global-sidebar__conversation { align-items: center; background: transparent; border: 0; border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: grid; font: var(--v2-type-body); gap: var(--v2-space-2); grid-template-columns: auto minmax(0, 1fr) auto; min-height: var(--v2-touch-target-min); padding: 0 var(--v2-space-3); text-align: left; width: 100%; }
.global-sidebar__conversation:hover, .global-sidebar__conversation--active { background: var(--v2-color-bg-surface-secondary); color: var(--v2-color-text-primary); }
.global-sidebar__conversation--active { box-shadow: inset 2px 0 0 var(--v2-color-brand-primary); }
.global-sidebar__conversation span { overflow-wrap: anywhere; white-space: normal; }
.global-sidebar__conversation time { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.global-sidebar__history-empty { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); margin: 0; padding: var(--v2-space-2) var(--v2-space-3); }
.global-sidebar__module { display: grid; gap: var(--v2-space-4); }
.global-sidebar__module > h2 { color: var(--v2-color-text-secondary); font: 650 var(--v2-type-caption-size)/var(--v2-type-caption-line-height) var(--v2-font-family-sans); margin: 0; padding: 0 var(--v2-space-3); }
.global-sidebar__module-group { display: grid; gap: var(--v2-space-1); }
.global-sidebar__module-group h3 { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); margin: 0; padding: var(--v2-space-1) var(--v2-space-3); }
.global-sidebar__module-row { align-items: center; border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: grid; gap: var(--v2-space-3); grid-template-columns: auto minmax(0, 1fr); min-height: var(--v2-touch-target-min); padding: var(--v2-space-2) var(--v2-space-3); position: relative; text-decoration: none; }
.global-sidebar__module-row:hover { background: var(--v2-color-bg-surface-secondary); color: var(--v2-color-text-primary); }
.global-sidebar__module-row > svg { color: var(--v2-color-text-tertiary); }
.global-sidebar__module-row > span { display: grid; min-width: 0; }
.global-sidebar__module-row strong { font: var(--v2-type-label); overflow-wrap: anywhere; white-space: normal; }
.global-sidebar__module-row small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.global-sidebar__module-row--active { background: color-mix(in srgb, var(--v2-color-selected-surface) 74%, transparent); color: var(--v2-color-data-strong); }
.global-sidebar__module-row--active::before { background: var(--v2-color-brand-primary); border-radius: var(--v2-radius-pill); bottom: var(--v2-space-3); content: ''; left: 0; position: absolute; top: var(--v2-space-3); width: 2px; }
.global-sidebar__module-row--static { cursor: default; }
.global-sidebar__module-row--static:hover { background: transparent; color: var(--v2-color-text-secondary); }
.global-sidebar__module-empty { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); margin: 0; padding: var(--v2-space-2) var(--v2-space-3); }
.global-sidebar__footer { border-top: var(--v2-divider); padding-top: var(--v2-space-3); }
.global-sidebar:not(.global-sidebar--assistant-baseline) .global-sidebar__footer { margin-top: var(--v2-space-3); }
.global-sidebar__user-menu { position: relative; }
.global-sidebar__user-menu summary { align-items: center; border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); cursor: pointer; display: flex; gap: var(--v2-space-3); list-style: none; min-height: var(--v2-control-lg); padding: var(--v2-space-1) var(--v2-space-3); }
.global-sidebar__user-menu summary::-webkit-details-marker { display: none; }
.global-sidebar__user-menu summary:hover { background: var(--v2-color-bg-surface-secondary); color: var(--v2-color-text-primary); }
.global-sidebar__identity { flex: 1; }
.global-sidebar__user-chevron { flex: 0 0 auto; transition: transform var(--v2-motion-fast); }
.global-sidebar__user-menu[open] .global-sidebar__user-chevron { transform: rotate(180deg); }
.global-sidebar__user-popover { background: var(--v2-color-bg-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-overlay); bottom: calc(100% + var(--v2-space-2)); box-shadow: var(--v2-shadow-overlay); display: grid; gap: var(--v2-space-1); left: 0; padding: var(--v2-space-2); position: absolute; width: calc(100% + var(--v2-space-4)); z-index: var(--v2-z-dropdown); }
.global-sidebar__user-summary { border-bottom: var(--v2-divider); display: grid; margin-bottom: var(--v2-space-1); padding: var(--v2-space-2) var(--v2-space-3) var(--v2-space-3); }
.global-sidebar__user-popover :where(a, button) { align-items: center; background: transparent; border: 0; border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: flex; font: var(--v2-type-label); gap: var(--v2-space-3); min-height: var(--v2-control-md); padding: 0 var(--v2-space-3); text-decoration: none; width: 100%; }
.global-sidebar__user-popover :where(a, button):hover { background: var(--v2-color-bg-surface-secondary); color: var(--v2-color-text-primary); }
.global-sidebar :where(a, button, input):focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.sr-only { height: 1px; margin: -1px; overflow: hidden; position: absolute; width: 1px; clip: rect(0, 0, 0, 0); }

@media (min-width: 769px) and (max-width: 1439px) {
  .global-sidebar { flex-basis: var(--v2-navigation-compact); width: var(--v2-navigation-compact); }
}

@media (max-width: 768px) {
  .global-sidebar { align-items: stretch; background: color-mix(in srgb, var(--v2-color-sidebar-surface) 88%, white); border-right: 0; border-top: var(--v2-divider); bottom: 0; flex-direction: row; height: var(--v2-content-safe-bottom); left: 0; padding: var(--v2-space-2) var(--v2-space-4) calc(var(--v2-space-2) + var(--v2-mobile-safe-bottom)); position: fixed; right: 0; top: auto; width: 100%; }
  .global-sidebar__brand-row, .global-sidebar__secondary, .global-sidebar__footer { display: none; }
  .global-sidebar__nav, .global-sidebar:not(.global-sidebar--assistant-baseline) .global-sidebar__nav { background: transparent; border: 0; display: grid; flex: 1; gap: var(--v2-space-1); grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 0; padding: 0; }
  .global-sidebar__link { flex-direction: column; font: var(--v2-type-caption); gap: var(--v2-space-0-5); justify-content: center; line-height: var(--v2-type-caption-line-height); min-height: var(--v2-control-lg); padding: var(--v2-space-1); white-space: nowrap; }
  .global-sidebar__link--active { background: transparent; box-shadow: none; color: var(--v2-color-data-strong) !important; }
  .global-sidebar__link--active:hover { background: transparent; }
  .global-sidebar__link--active::before { background: var(--v2-color-data-strong); bottom: auto; height: 2px; left: 50%; top: calc(var(--v2-space-2) * -1); transform: translateX(-50%); width: 64px; }
  .global-sidebar.global-sidebar--drawer-open { align-items: stretch; border-right: var(--v2-divider); border-top: 0; bottom: 0; box-shadow: var(--v2-shadow-overlay); flex-direction: column; height: 100dvh; padding: var(--v2-space-4); right: auto; top: 0; width: min(330px, 88vw); }
  .global-sidebar--drawer-open .global-sidebar__brand-row { display: flex; }
  .global-sidebar--drawer-open .global-sidebar__drawer-close { display: inline-flex; }
  .global-sidebar--drawer-open .global-sidebar__secondary { display: block; }
  .global-sidebar--drawer-open .global-sidebar__footer { display: block; }
  .global-sidebar--drawer-open .global-sidebar__nav { border: 0; border-bottom: var(--v2-divider); display: grid; flex: 0 0 auto; grid-template-columns: 1fr; margin-top: var(--v2-space-4); padding: 0 0 var(--v2-space-4); }
  .global-sidebar--drawer-open:not(.global-sidebar--assistant-baseline) .global-sidebar__nav { background: color-mix(in srgb, var(--v2-color-navigation-surface) 78%, transparent); border: var(--v2-border-subtle); margin-top: var(--v2-space-3); padding: var(--v2-space-2); }
  .global-sidebar--drawer-open .global-sidebar__link { flex-direction: row; font: var(--v2-type-label); gap: var(--v2-space-3); justify-content: flex-start; line-height: var(--v2-type-label-line-height); min-height: var(--v2-touch-target-min); padding: 0 var(--v2-space-3); }
  .global-sidebar--drawer-open .global-sidebar__link--active { background: linear-gradient(90deg, var(--v2-color-selected-surface), color-mix(in srgb, var(--v2-color-selected-surface) 60%, transparent)); color: var(--v2-color-data-strong); }
  .global-sidebar--drawer-open .global-sidebar__link--active::before { bottom: auto; height: 24px; left: 0; top: 50%; transform: translateY(-50%); width: 2px; }
}
</style>

<style scoped>
@media(min-width:769px) {
  .global-sidebar--product { background:#103d48; border-color:#245461; color:#d9eaed; }
  .global-sidebar--product .global-sidebar__brand-copy strong,.global-sidebar--product .global-sidebar__module h2,.global-sidebar--product .global-sidebar__module-row strong { color:#ecf7f8; }
  .global-sidebar--product .global-sidebar__brand-copy small,.global-sidebar--product .global-sidebar__module h3,.global-sidebar--product .global-sidebar__module-row small { color:#9cbbc3; }
  .global-sidebar--product .global-sidebar__nav { background:#103d48!important; border-color:#32616b!important; }
  .global-sidebar--product .global-sidebar__link,.global-sidebar--product .global-sidebar__module-row { color:#c4dce1; }
  .global-sidebar--product .global-sidebar__link--active,.global-sidebar--product .global-sidebar__module-row--active { background:#205d67!important; color:#e4ffff!important; border-color:#3f8390; }
  .global-sidebar--product .global-sidebar__footer { border-color:#32616b; }
  .global-sidebar--product .global-sidebar__brand-row,.global-sidebar--product .global-sidebar__secondary { background:transparent!important; border-color:transparent!important; }
  .global-sidebar--product .global-sidebar__user-menu > summary,.global-sidebar--product .global-sidebar__identity strong { color:#e4f2f4; }
  .global-sidebar--product .global-sidebar__identity small { color:#a9c9d0; }
}
</style>

<style scoped>
@media(min-width:769px){
  .global-sidebar--product { background:linear-gradient(165deg,#123f4a,#103641); }
  .global-sidebar--product .global-sidebar__nav { border-color:#ffffff18!important; background:#ffffff03!important; }
  .global-sidebar--product .global-sidebar__link--active,.global-sidebar--product .global-sidebar__module-row--active { background:linear-gradient(100deg,#278b8b69,#21637366)!important; box-shadow:inset 0 1px 0 #8de0d52e,0 3px 9px #062e351a; }
  .global-sidebar--product .global-sidebar__module h3 { letter-spacing:.08em; font-size:11px; margin-top:4px; padding-bottom:4px; color:#8eb2ba; }
  .global-sidebar--product .global-sidebar__module-row { margin-block:2px; padding-block:8px; border-radius:8px; }
  .global-sidebar--product .global-sidebar__module-row small { margin-top:3px; font-size:11px; color:#95b8c0; }
  .global-sidebar--product .global-sidebar__module-row:hover { background:#ffffff09; }
  .global-sidebar--product .global-sidebar__module-row--active strong { color:#edffff; }
}
</style>
