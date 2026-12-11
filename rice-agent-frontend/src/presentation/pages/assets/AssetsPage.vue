<template>
  <AppPageLayout class="assets-page" width="wide">
    <template #header>
      <AppPageHeader title="数据" description="查看当前账号已授权的影像资产、真实归属范围与分析就绪状态。">
        <template #eyebrow>数据工作区</template>
        <template #actions>
          <AppButton variant="secondary" @click="openForViewport">
            <template #leading><PanelRightOpen :size="17" aria-hidden="true" /></template>数据上下文
          </AppButton>
          <AppButton v-if="canUpload" @click="openUpload">
            <template #leading><Upload :size="17" aria-hidden="true" /></template>上传影像
          </AppButton>
        </template>
      </AppPageHeader>
    </template>

    <AppAlert v-if="state.error.value" tone="error" title="授权数据目录未能加载"><span role="alert">{{ state.error.value }}</span></AppAlert>
    <AppAlert v-else-if="state.readinessFailureCount.value" tone="warning" title="部分就绪状态暂不可用">
      {{ state.readinessFailureCount.value }} 个数据范围未能完成就绪状态核对；相关资产保留真实归属，但不会显示为可用于分析。
    </AppAlert>

    <section class="assets-page__filters" aria-labelledby="asset-filter-title">
      <header><div><h2 id="asset-filter-title">筛选数据</h2><p>筛选项只来自当前授权目录，不推断 Farm、Field、模态或生产季。</p></div><AppButton size="small" variant="ghost" @click="state.clearFilters">清除筛选</AppButton></header>
      <div class="assets-page__filter-grid">
        <AppSelect v-model="state.farmFilter.value" label="农场" placeholder="全部农场" :options="farmOptions" />
        <AppSelect v-model="state.fieldFilter.value" label="田块" placeholder="全部田块" :options="fieldFilterOptions" />
        <AppSelect v-model="state.modalityFilter.value" label="数据类型" placeholder="全部类型" :options="modalityOptions" />
        <AppSelect v-model="state.readinessFilter.value" label="就绪状态" placeholder="全部状态" :options="readinessOptions" />
        <AppInput v-model="state.dateFrom.value" type="date" label="采集日期从" />
        <AppInput v-model="state.dateTo.value" type="date" label="采集日期至" />
      </div>
    </section>

    <section class="assets-page__catalog" aria-labelledby="asset-catalog-title">
      <header><div><h2 id="asset-catalog-title">影像资产</h2><p>共 {{ state.filteredItems.value.length }} 项；每项均来自逐对象授权后的真实目录。</p></div><AppButton size="small" variant="secondary" :loading="state.loading.value" @click="state.load">刷新</AppButton></header>
      <div v-if="state.loading.value" class="assets-page__loading" role="status" aria-label="正在加载授权数据目录"><AppSkeleton v-for="index in 6" :key="index" height="72px" /></div>
      <AppEmptyState v-else-if="!state.filteredItems.value.length && !state.error.value" title="没有匹配的数据" description="当前授权范围暂无符合这些筛选条件的影像资产。">
        <template #icon><Database :size="26" aria-hidden="true" /></template>
      </AppEmptyState>
      <ul v-else class="assets-page__list" aria-label="已授权影像资产">
        <AssetRow v-for="asset in state.filteredItems.value" :key="asset.assetId" :asset="asset" @select="selectAsset" />
      </ul>
    </section>

    <section class="assets-page__boundary" aria-labelledby="other-data-title">
      <h2 id="other-data-title">其他数据边界</h2>
      <p>土壤采样继续在对应田块的数据区按真实范围展示；边界文件只作为既有影像登记附件使用。当前没有安全的全局土壤或 AOI 目录，因此这里不把它们伪装成影像资产，也不提供地图预览。</p>
    </section>

    <AppDrawer :open="Boolean(selectedAsset)" title="影像详情" @close="clearSelectedAsset">
      <AssetDetailPanel v-if="selectedAsset" :asset="selectedAsset" @open-field="openFieldData" />
    </AppDrawer>

    <AppDrawer :open="uploadOpen" title="上传影像" @close="uploadOpen = false">
      <div class="assets-page__upload">
        <AppAlert tone="info" title="明确选择授权范围">上传必须绑定真实 Farm、Field 与生产季；上传登记成功不代表已经满足分析条件。</AppAlert>
        <div class="assets-page__upload-scope">
          <AppSelect v-model="uploadFarmId" label="农场" placeholder="选择已授权农场" :options="farmOptions" required />
          <AppSelect v-model="uploadFieldId" label="田块" placeholder="选择已授权田块" :options="uploadFieldOptions" :disabled="!uploadFarmId" required />
          <AppSelect v-model="uploadSeasonId" label="生产季" placeholder="选择真实生产季" :options="uploadSeasonOptions" :disabled="!uploadFieldId" required />
        </div>
        <ImageryUpload
          v-if="uploadScopeComplete"
          :farm-id="uploadFarmId"
          :field-id="uploadFieldId"
          :season-id="uploadSeasonId"
          context-locked
          @uploaded="handleUploaded"
        />
        <AppEmptyState v-else title="先确认上传范围" description="完成 Farm、Field 与生产季选择后，才会显示影像登记表单。" />
      </div>
    </AppDrawer>

    <AppDrawer :open="compactOpen" title="数据上下文" side="right" @close="compactOpen = false"><AssetContextPanel class="assets-page__drawer-context" /></AppDrawer>
  </AppPageLayout>
</template>

<script setup lang="ts">
import { computed, defineAsyncComponent, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Database, PanelRightOpen, Upload } from '@lucide/vue'
import { AppAlert, AppButton, AppDrawer, AppEmptyState, AppInput, AppPageHeader, AppSelect, AppSkeleton } from '@/design'
import type { AssetPresentation } from '@/domain/asset'
import type { ImageryAsset } from '@/types/imagery'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useAuthStore } from '@/stores/auth'
import { useContextStore } from '@/stores/context'
import { useAssetCatalog } from '@/presentation/composables/useAssetCatalog'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'
import AppPageLayout from '@/presentation/layouts/AppPageLayout.vue'
import AssetRow from '@/presentation/components/assets/AssetRow.vue'
import AssetDetailPanel from '@/presentation/components/assets/AssetDetailPanel.vue'
import AssetContextPanel from '@/presentation/components/assets/AssetContextPanel.vue'

const ImageryUpload = defineAsyncComponent(() => import('@/components/rice-agent/ImageryUploadCenter.vue'))
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const context = useContextStore()
const state = useAssetCatalog()
const { compactOpen, openForViewport } = useContextPanelState()
const uploadOpen = ref(false)
const catalogLoaded = ref(false)
const uploadFarmId = ref('')
const uploadFieldId = ref('')
const uploadSeasonId = ref('')
const canUpload = computed(() => Boolean(auth.capabilities?.can_upload_imagery))
const selectedAsset = computed(() => {
  const id = typeof route.query.asset === 'string' ? route.query.asset : ''
  return state.items.value.find(item => item.assetId === id) || null
})
const farmOptions = computed(() => state.farms.value.map(farm => ({ value: farm.farm_id, label: farm.farm_name })))
const fieldFilterOptions = computed(() => state.fields.value.filter(field => !state.farmFilter.value || field.farm_id === state.farmFilter.value).map(field => ({ value: field.field_id, label: field.field_name })))
const uploadFieldOptions = computed(() => state.fields.value.filter(field => field.farm_id === uploadFarmId.value).map(field => ({ value: field.field_id, label: field.field_name })))
const uploadSeasonOptions = computed(() => state.seasons.value.filter(season => season.farm_id === uploadFarmId.value && season.field_id === uploadFieldId.value).map(season => ({ value: season.season_id, label: season.season_name || `${season.year} ${season.crop}` })))
const modalityOptions = computed(() => state.modalityOptions.value.map(value => ({ value, label: value })))
const readinessOptions = [
  { value: 'ready', label: '可用于分析' },
  { value: 'needs_attention', label: '需要处理' },
  { value: 'unavailable', label: '暂不可用' },
]
const uploadScopeComplete = computed(() => Boolean(
  state.farms.value.some(farm => farm.farm_id === uploadFarmId.value)
  && state.fields.value.some(field => field.field_id === uploadFieldId.value && field.farm_id === uploadFarmId.value)
  && state.seasons.value.some(season => season.season_id === uploadSeasonId.value && season.farm_id === uploadFarmId.value && season.field_id === uploadFieldId.value),
))

function selectAsset(asset: AssetPresentation) {
  void router.replace({ name: ROUTE_NAMES.assets, query: { asset: asset.assetId } })
}
function clearSelectedAsset() {
  void router.replace({ name: ROUTE_NAMES.assets })
}
function openFieldData(fieldId: string) {
  if (!state.fields.value.some(field => field.field_id === fieldId)) return
  void router.push({ name: ROUTE_NAMES.fieldDetail, params: { fieldId }, query: { tab: 'data' } })
}
function openUpload() {
  const currentFarm = context.currentFarm?.farm_id || ''
  const currentField = context.currentField?.field_id || ''
  const currentSeason = context.currentSeason?.season_id || ''
  uploadFarmId.value = state.farms.value.some(farm => farm.farm_id === currentFarm) ? currentFarm : ''
  uploadFieldId.value = state.fields.value.some(field => field.field_id === currentField && field.farm_id === uploadFarmId.value) ? currentField : ''
  uploadSeasonId.value = state.seasons.value.some(season => season.season_id === currentSeason && season.field_id === uploadFieldId.value) ? currentSeason : ''
  uploadOpen.value = true
}
async function handleUploaded(asset: ImageryAsset) {
  await state.load()
  uploadOpen.value = false
  const mapped = state.items.value.find(item => item.assetId === asset.asset_id)
  if (mapped) selectAsset(mapped)
}

watch(() => state.farmFilter.value, () => {
  if (state.fieldFilter.value && !fieldFilterOptions.value.some(option => option.value === state.fieldFilter.value)) state.fieldFilter.value = ''
})
watch(uploadFarmId, (value, previous) => { if (previous && value !== previous) { uploadFieldId.value = ''; uploadSeasonId.value = '' } })
watch(uploadFieldId, (value, previous) => { if (previous && value !== previous) uploadSeasonId.value = '' })
watch([catalogLoaded, () => route.query.asset], ([loaded, asset]) => {
  if (loaded && typeof asset === 'string' && !selectedAsset.value) clearSelectedAsset()
})
onMounted(async () => { await state.load(); catalogLoaded.value = true })
</script>

<style scoped>
.assets-page :deep(.app-page-layout__content) { display: grid; gap: var(--v2-space-8); }
.assets-page__filters, .assets-page__catalog, .assets-page__boundary { display: grid; gap: var(--v2-space-4); }
.assets-page__filters > header, .assets-page__catalog > header { align-items: flex-end; display: flex; gap: var(--v2-space-4); justify-content: space-between; }
.assets-page__filters h2, .assets-page__catalog h2, .assets-page__boundary h2 { font: var(--v2-type-section-title); margin: 0; }
.assets-page__filters p, .assets-page__catalog p, .assets-page__boundary p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: var(--v2-space-1) 0 0; }
.assets-page__filter-grid { display: grid; gap: var(--v2-space-3); grid-template-columns: repeat(3, minmax(0, 1fr)); }
.assets-page__list { list-style: none; margin: 0; padding: 0; }
.assets-page__loading { display: grid; gap: var(--v2-space-2); }
.assets-page__boundary { border-top: var(--v2-divider); padding-top: var(--v2-space-6); }
.assets-page__upload { display: grid; gap: var(--v2-space-6); }
.assets-page__upload-scope { display: grid; gap: var(--v2-space-3); }
.assets-page__drawer-context { margin: calc(var(--v2-space-6) * -1); min-height: 100%; }

@media (max-width: 1023px) { .assets-page__filter-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); } }
@media (max-width: 767px) {
  .assets-page__filter-grid { grid-template-columns: 1fr; }
  .assets-page__filters > header, .assets-page__catalog > header { align-items: stretch; flex-direction: column; }
  .assets-page :deep(.app-page-header__actions) { width: 100%; }
  .assets-page :deep(.app-page-header__actions .app-button) { flex: 1; }
}
</style>
