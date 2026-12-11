<template>
  <AppPageLayout class="field-page" width="standard">
    <template #header>
      <nav class="field-page__breadcrumb" aria-label="面包屑">
        <RouterLink :to="{ name: ROUTE_NAMES.farms }"><ArrowLeft :size="16" aria-hidden="true" />返回我的农田</RouterLink>
        <span>田块工作区</span>
      </nav>
    </template>

    <div v-if="state.loading.value" class="field-page__loading" role="status" aria-label="正在加载田块工作区">
      <AppSkeleton height="42px" width="55%" />
      <AppSkeleton height="92px" />
      <AppSkeleton height="44px" />
      <AppSkeleton height="220px" />
    </div>

    <section v-else-if="state.errorKind.value" class="field-page__error" role="alert">
      <ShieldX v-if="state.errorKind.value === 'forbidden'" :size="34" aria-hidden="true" />
      <FileQuestion v-else :size="34" aria-hidden="true" />
      <h1>{{ errorTitle }}</h1>
      <p>{{ errorMessage }}</p>
      <AppButton variant="secondary" @click="router.push({ name: ROUTE_NAMES.farms })">返回我的农田</AppButton>
    </section>

    <div v-else-if="state.field.value" class="field-page__workspace">
      <AppPageHeader variant="entity" :title="state.field.value.name" :description="`${state.field.value.farmName} · ${state.field.value.areaLabel}`">
        <template #eyebrow>田块业务中心</template>
        <div class="field-page__scope-summary">
          <AppStatus state="success">授权田块已确认</AppStatus>
          <span><CalendarDays :size="15" aria-hidden="true" />{{ state.field.value.seasonLabel }}</span>
        </div>
        <template #actions>
          <AppButton variant="secondary" @click="openForViewport">
            <template #leading><MapPinned :size="17" aria-hidden="true" /></template>
            当前范围
          </AppButton>
          <AppButton @click="aiSidecarOpen = true">
            <template #leading><Sparkles :size="17" aria-hidden="true" /></template>
            与 AI 协作
          </AppButton>
        </template>
      </AppPageHeader>

      <AppTabs :model-value="activeTab" :items="tabs" label="田块工作区分区" id-prefix="field-detail" @update:model-value="selectTab" />

      <section :id="`field-detail-panel-${activeTab}`" class="field-page__section" role="tabpanel" :aria-labelledby="`field-detail-tab-${activeTab}`" tabindex="0">
        <FieldOverview v-if="activeTab === 'overview'" :field="state.field.value" @tab="selectTab" @result="viewResult" />
        <FieldData
          v-else-if="activeTab === 'data'"
          :assets="state.assets.value"
          :soil="state.soil.value!"
          :error="state.dataError.value"
          :can-upload="Boolean(auth.capabilities?.can_upload_imagery)"
          :farm-id="state.field.value.farmId"
          :farm-name="state.field.value.farmName"
          :field-id="state.field.value.fieldId"
          :field-name="state.field.value.name"
          :season-id="state.resolution.value?.selectedSeason?.season_id"
          :season-name="state.resolution.value?.selectedSeason?.season_name || ''"
          @retry="state.load"
          @ask-ai="aiSidecarOpen = true"
          @open-tool="openToolFromAsset"
          @uploaded="state.load"
        />
        <FieldRecords
          v-else-if="activeTab === 'records'"
          :records="state.records.value"
          :error="state.recordsError.value"
          :farm-id="state.field.value.farmId"
          :field-id="state.field.value.fieldId"
          :season-id="state.resolution.value?.selectedSeason?.season_id"
          :can-manage-operations="Boolean(auth.capabilities?.can_manage_cultivation_records)"
          :can-manage-fertilizer="Boolean(auth.capabilities?.can_manage_fertilizer_records)"
          @retry="state.load"
        />
        <FieldResults v-else :results="state.results.value" :error="state.resultsError.value" @view="viewResult" @ask-ai="aiSidecarOpen = true" @retry="state.load" />
      </section>
    </div>

    <AppDrawer :open="compactOpen" title="生产上下文" side="right" @close="compactOpen = false">
      <ProductionContextPanel class="field-page__drawer-context" />
    </AppDrawer>
    <AppDrawer :open="aiSidecarOpen" title="继续与 AI 协作" side="right" @close="aiSidecarOpen = false">
      <FieldAISidecar v-if="state.field.value" :field-name="state.field.value.name" :asset-count="state.assets.value.length" :result-count="state.results.value.length" @close="aiSidecarOpen = false" @open-assistant="askAboutField" />
    </AppDrawer>
  </AppPageLayout>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ArrowLeft, CalendarDays, FileQuestion, MapPinned, ShieldX, Sparkles } from '@lucide/vue'
import { AppButton, AppDrawer, AppPageHeader, AppSkeleton, AppStatus, AppTabs } from '@/design'
import { ROUTE_NAMES } from '@/router/routeNames'
import { fieldHandoffQuery } from '@/presentation/composables/useCrossModuleHandoff'
import { normalizeFieldTab } from '@/presentation/services/fieldResolution'
import { useFieldPage } from '@/presentation/composables/useFieldPage'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'
import { useAuthStore } from '@/stores/auth'
import { useContextStore } from '@/stores/context'
import AppPageLayout from '@/presentation/layouts/AppPageLayout.vue'
import ProductionContextPanel from '@/presentation/components/production/ProductionContextPanel.vue'
import FieldOverview from '@/presentation/components/fields/FieldOverview.vue'
import FieldData from '@/presentation/components/fields/FieldData.vue'
import FieldRecords from '@/presentation/components/fields/FieldRecords.vue'
import FieldResults from '@/presentation/components/fields/FieldResults.vue'
import FieldAISidecar from '@/presentation/components/fields/FieldAISidecar.vue'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const context = useContextStore()
const state = useFieldPage()
const { compactOpen, openForViewport } = useContextPanelState()
const aiSidecarOpen = ref(false)
const activeTab = computed(() => normalizeFieldTab(route.query.tab))
const tabs = computed(() => [
  { id: 'overview', label: '概览' },
  { id: 'data', label: '数据', count: state.assets.value.length + (state.soil.value?.sampleCount ? 1 : 0) },
  { id: 'records', label: '生产记录', count: state.records.value.length },
  { id: 'results', label: '成果', count: state.results.value.length },
])
const errorTitle = computed(() => state.errorKind.value === 'forbidden' ? '无权查看此田块' : state.errorKind.value === 'not_found' ? '没有找到此田块' : '田块暂时不可用')
const errorMessage = computed(() => state.errorKind.value === 'forbidden' ? '当前账号没有访问此田块的权限。' : state.errorKind.value === 'not_found' ? '该田块不存在或已不在当前授权范围。' : '田块服务暂时无法响应，请稍后重试。')

function selectTab(value: string) {
  const tab = normalizeFieldTab(value)
  void router.push({ name: ROUTE_NAMES.fieldDetail, params: { fieldId: route.params.fieldId }, query: tab === 'overview' ? {} : { tab } })
}
function viewResult(resultId: string) {
  const field = state.field.value
  void router.push({ name: ROUTE_NAMES.resultDetail, params: { resultId }, query: field ? fieldHandoffQuery(field.fieldId, state.resolution.value?.selectedSeason?.season_id || '', 'results') : {} })
}
function openToolFromAsset(payload: { tool: 'rgb' | 'multispectral'; assetId: string }) {
  const field = state.field.value
  if (!field) return
  const routeName = payload.tool === 'rgb' ? ROUTE_NAMES.expertRgb : ROUTE_NAMES.expertMultispectral
  void router.push({ name: routeName, query: fieldHandoffQuery(field.fieldId, state.resolution.value?.selectedSeason?.season_id || '', 'data', { farm: field.farmId, field: field.fieldId, asset: payload.assetId }) })
}
function askAboutField() {
  aiSidecarOpen.value = false
  if (state.field.value && context.currentField?.field_id === state.field.value.fieldId) void router.push({ name: ROUTE_NAMES.assistant, query: fieldHandoffQuery(state.field.value.fieldId, state.resolution.value?.selectedSeason?.season_id || '', activeTab.value) })
}

watch(() => route.query.tab, value => {
  if (value !== undefined && normalizeFieldTab(value) !== value) void router.replace({ name: ROUTE_NAMES.fieldDetail, params: { fieldId: route.params.fieldId } })
}, { immediate: true })
</script>

<style scoped>
.field-page__breadcrumb { align-items: center; background: var(--v2-color-navigation-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-tertiary); display: flex; flex-wrap: wrap; font: var(--v2-type-caption); gap: var(--v2-space-3); justify-content: space-between; padding: var(--v2-space-2) var(--v2-space-3); }
.field-page__breadcrumb a { align-items: center; color: var(--v2-color-brand-active); display: inline-flex; font: var(--v2-type-label); gap: var(--v2-space-2); text-decoration: none; }
.field-page__breadcrumb a:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.field-page__loading { display: grid; gap: var(--v2-space-4); }
.field-page__error { align-items: center; display: flex; flex-direction: column; gap: var(--v2-space-3); justify-content: center; min-height: 60vh; text-align: center; }
.field-page__error svg { color: var(--v2-color-state-warning); }
.field-page__error h1 { font: var(--v2-type-page-title); margin: 0; }
.field-page__error p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.field-page__workspace { display: grid; gap: var(--v2-space-6); }
.field-page__scope-summary { align-items: center; display: flex; flex-wrap: wrap; gap: var(--v2-space-3); }
.field-page__scope-summary > span { align-items: center; color: var(--v2-color-text-secondary); display: inline-flex; font: var(--v2-type-label); gap: var(--v2-space-2); }
.field-page__section { background: var(--v2-color-group-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); outline: none; padding: var(--v2-space-6); }
.field-page__section:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.field-page__drawer-context { margin: calc(var(--v2-space-6) * -1); min-height: 100%; }

@media (max-width: 767px) {
  .field-page__breadcrumb a { min-height: var(--v2-touch-target-min); }
  .field-page__workspace { gap: var(--v2-space-4); }
  .field-page__section { padding: var(--v2-space-4); }
  .field-page :deep(.app-page-header) { gap: var(--v2-space-4); }
  .field-page :deep(.app-page-header__actions) { width: 100%; }
  .field-page :deep(.app-page-header__actions .app-button) { flex: 1 1 160px; }
}
</style>
