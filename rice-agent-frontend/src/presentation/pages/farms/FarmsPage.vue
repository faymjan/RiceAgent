<template>
  <AppPageLayout class="farms-page" width="standard">
    <template #header>
      <AppPageHeader title="我的农田" variant="entity" description="按农场找到田块，进入后查看数据、生产记录与成果。">
        <template #actions>
          <AppButton variant="secondary" @click="openForViewport">
            <template #leading><MapPinned :size="16" aria-hidden="true" /></template>
            当前范围
          </AppButton>
          <AppButton variant="secondary" :loading="state.loading.value" @click="state.load()">
            <template #leading><RefreshCw :size="16" aria-hidden="true" /></template>
            刷新
          </AppButton>
        </template>
      </AppPageHeader>
    </template>

    <div v-if="state.loading.value" class="farms-page__loading" role="status" aria-label="正在加载我的农田">
      <AppSkeleton v-for="index in 5" :key="index" height="72px" />
    </div>
    <AppAlert v-else-if="state.error.value" tone="error" title="农田信息暂时无法加载"><span role="alert">{{ state.error.value }}</span></AppAlert>
    <AppEmptyState v-else-if="!state.groups.value.length" title="还没有可查看的田块" description="当前账号没有可查看的农场或田块，请联系管理员确认访问范围。">
      <template #icon><Sprout :size="24" aria-hidden="true" /></template>
    </AppEmptyState>
    <section v-else class="farms-page__hierarchy" aria-label="已授权农田">
      <header class="farms-page__collection-heading">
        <div><h2>{{ selectedFarmName || '可继续工作的田块' }}</h2><p>{{ selectedFarmName ? '当前只显示这个农场内已授权的田块。' : `当前账号可访问 ${fieldCount} 块田块。` }}</p></div>
        <label class="farms-page__search"><Search :size="16" aria-hidden="true" /><span class="sr-only">搜索农场或田块</span><input v-model.trim="search" type="search" placeholder="搜索农场或田块" /></label>
      </header>
      <AppEmptyState v-if="selectedFarmId && !selectedFarmName" title="无法访问该农场" description="该农场不存在或不在当前授权范围内。"><template #actions><AppButton variant="secondary" @click="clearFilter">返回我的农田</AppButton></template></AppEmptyState>
      <AppEmptyState v-else-if="!filteredGroups.length" title="没有匹配的农场或田块" description="请调整搜索内容，或返回查看全部农田。"><template #actions><AppButton variant="secondary" @click="clearFilter">查看全部农田</AppButton></template></AppEmptyState>
      <template v-else><FarmGroup v-for="(group, index) in filteredGroups" :key="group.farmId" :group="group" :index="index" :selected="Boolean(selectedFarmId)" @open="openField" @open-farm="openFarm" /></template>
    </section>

    <AppDrawer :open="compactOpen" title="生产上下文" side="right" @close="compactOpen = false">
      <ProductionContextPanel class="farms-page__drawer-context" />
    </AppDrawer>
  </AppPageLayout>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { MapPinned, RefreshCw, Search, Sprout } from '@lucide/vue'
import { AppAlert, AppButton, AppDrawer, AppEmptyState, AppPageHeader, AppSkeleton } from '@/design'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useFarms } from '@/presentation/composables/useFarms'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'
import AppPageLayout from '@/presentation/layouts/AppPageLayout.vue'
import FarmGroup from '@/presentation/components/farms/FarmGroup.vue'
import ProductionContextPanel from '@/presentation/components/production/ProductionContextPanel.vue'

const router = useRouter()
const route = useRoute()
const state = useFarms()
const { compactOpen, openForViewport } = useContextPanelState()
const search = ref('')
const selectedFarmId = computed(() => typeof route.params.farmId === 'string' ? route.params.farmId : '')
const selectedFarmName = computed(() => state.groups.value.find(group => group.farmId === selectedFarmId.value)?.name || '')
const filteredGroups = computed(() => {
  const term = search.value.toLocaleLowerCase()
  return state.groups.value
    .filter(group => !selectedFarmId.value || group.farmId === selectedFarmId.value)
    .map(group => ({ ...group, fields: group.fields.filter(field => !term || `${group.name} ${field.name}`.toLocaleLowerCase().includes(term)) }))
    .filter(group => group.fields.length)
})
const fieldCount = computed(() => filteredGroups.value.reduce((total, group) => total + group.fields.length, 0))

function openField(fieldId: string) {
  void router.push({ name: ROUTE_NAMES.fieldDetail, params: { fieldId } })
}
function openFarm(farmId: string) { void router.push({ name: 'farmDetail', params: { farmId } }) }
function clearFilter() { search.value = ''; if (selectedFarmId.value) void router.push({ name: ROUTE_NAMES.farms }) }
</script>

<style scoped>
.farms-page :deep(.app-page-layout__content) { display: grid; gap: var(--v2-space-8); }
.farms-page__loading { display: grid; gap: var(--v2-space-2); }
.farms-page__hierarchy { background: linear-gradient(180deg, var(--v2-color-group-surface), color-mix(in srgb, var(--v2-color-group-surface) 48%, var(--v2-color-bg-canvas))); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); display: grid; gap: var(--v2-space-8); padding: var(--v2-space-6); }
.farms-page__collection-heading { align-items: end; border-bottom: var(--v2-divider); display: flex; gap: var(--v2-space-5); justify-content: space-between; padding-bottom: var(--v2-space-4); }
.farms-page__collection-heading h2 { font: var(--v2-type-section-title); margin: 0; }
.farms-page__collection-heading p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: var(--v2-space-1) 0 0; }
.farms-page__search { align-items: center; background: var(--v2-color-bg-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); display: flex; gap: var(--v2-space-2); min-height: var(--v2-control-md); padding: 0 var(--v2-space-3); width: min(320px, 100%); }
.farms-page__search input { background: transparent; border: 0; color: var(--v2-color-text-primary); font: var(--v2-type-body); min-width: 0; outline: 0; width: 100%; }
.farms-page__search:focus-within { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.farms-page__drawer-context { margin: calc(var(--v2-space-6) * -1); min-height: 100%; }

@media (max-width: 767px) {
  .farms-page :deep(.app-page-header) { gap: var(--v2-space-4); }
  .farms-page :deep(.app-page-header__actions) { width: 100%; }
  .farms-page :deep(.app-page-header__actions .app-button) { flex: 1; }
  .farms-page__hierarchy { gap: var(--v2-space-6); }
  .farms-page__hierarchy { padding: var(--v2-space-4); }
  .farms-page__collection-heading { align-items: stretch; flex-direction: column; }
  .farms-page__search { width: 100%; }
}
</style>
