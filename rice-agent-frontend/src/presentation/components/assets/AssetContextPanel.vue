<template>
  <section class="asset-context" aria-labelledby="asset-context-title">
    <header class="asset-context__header">
      <div><span>数据工作支持</span><h2 id="asset-context-title">数据上下文</h2></div>
      <AppIconButton label="收起数据上下文" variant="ghost" size="small" aria-expanded="true" @click="closeForViewport"><PanelRightClose :size="18" aria-hidden="true" /></AppIconButton>
    </header>
    <AppTabs v-model="activeTab" :items="tabs" label="数据上下文" id-prefix="asset-context" />

    <div v-if="activeTab === 'data'" id="asset-context-panel-data" class="asset-context__body" role="tabpanel" aria-labelledby="asset-context-tab-data">
      <section class="panel-section">
        <h3>当前数据</h3>
        <div v-if="loading" role="status"><AppSkeleton height="80px" /></div>
        <AppAlert v-else-if="error" tone="error" title="资产上下文不可用">{{ error }}</AppAlert>
        <template v-else-if="asset">
          <div class="asset-summary"><Satellite :size="19" aria-hidden="true" /><span><strong>{{ asset.name }}</strong><small>{{ asset.modality }} · {{ formattedDate }}</small></span></div>
          <AppStatus :state="tone">{{ asset.statusLabel }}</AppStatus>
          <AppAlert v-if="asset.blocker" :tone="asset.status === 'failed' ? 'error' : 'warning'" :title="asset.statusLabel">{{ asset.blocker }}</AppAlert>
          <AppButton v-if="asset.scopeVerified" size="small" variant="secondary" @click="openFieldData">打开田块数据</AppButton>
        </template>
        <p v-else>从主工作区选择一项影像后，这里会显示真实模态、就绪状态与需要处理的问题。</p>
      </section>
      <section class="panel-section">
        <h3>数据边界</h3>
        <p>上传登记、分析就绪和结果可读是三个独立状态。页面不会根据文件名推断模态、波段或质量。</p>
      </section>
    </div>

    <div v-else id="asset-context-panel-context" class="asset-context__body" role="tabpanel" aria-labelledby="asset-context-tab-context">
      <section class="panel-section">
        <h3>资产归属</h3>
        <dl v-if="asset" class="scope-list">
          <div><dt>农场</dt><dd>{{ asset.farmName }}</dd></div>
          <div><dt>田块</dt><dd>{{ asset.fieldName }}</dd></div>
          <div><dt>生产季</dt><dd>{{ asset.seasonName }}</dd></div>
        </dl>
        <p v-else>尚未选择资产。</p>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { PanelRightClose, Satellite } from '@lucide/vue'
import { getAgentWorkspaceContext } from '@/api/agentWorkspace'
import { getImageryAsset, listFarms, listFields, listSeasons } from '@/api/imagery'
import { mapCatalogAssetForUser } from '@/adapters/asset'
import { AppAlert, AppButton, AppIconButton, AppSkeleton, AppStatus, AppTabs } from '@/design'
import type { AssetPresentation } from '@/domain/asset'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'

const route = useRoute()
const router = useRouter()
const { closeForViewport } = useContextPanelState()
const activeTab = ref('data')
const asset = ref<AssetPresentation | null>(null)
const loading = ref(false)
const error = ref('')
let requestEpoch = 0
let controller: AbortController | null = null
const tabs = computed(() => [
  { id: 'data', label: '数据' },
  ...(asset.value?.scopeVerified ? [{ id: 'context', label: '上下文' }] : []),
])
const formattedDate = computed(() => asset.value?.captureDate ? new Date(asset.value.captureDate).toLocaleDateString('zh-CN') : '采集日期未登记')
const tone = computed(() => ({
  ready: 'success', working: 'primary', complete: 'success', needs_attention: 'warning', unavailable: 'warning', failed: 'error',
} as const)[asset.value?.status || 'unavailable'])

function invalidate() {
  requestEpoch += 1
  controller?.abort()
  controller = null
}
async function loadSelection(value: unknown) {
  invalidate()
  asset.value = null
  error.value = ''
  activeTab.value = 'data'
  if (typeof value !== 'string' || !/^[A-Za-z0-9._:-]{1,160}$/.test(value)) return
  const epoch = requestEpoch
  controller = new AbortController()
  loading.value = true
  try {
    const raw = await getImageryAsset(value, controller.signal)
    const [farms, fields, seasons, workspace] = await Promise.all([
      listFarms(controller.signal),
      listFields({}, controller.signal),
      listSeasons({}, controller.signal),
      getAgentWorkspaceContext({ farm_id: raw.farm_id, field_id: raw.field_id, season_id: raw.season_id }, controller.signal),
    ])
    if (epoch !== requestEpoch) return
    const farm = farms.find(item => item.farm_id === raw.farm_id)
    const field = fields.find(item => item.field_id === raw.field_id)
    const season = seasons.find(item => item.season_id === raw.season_id)
    const verified = Boolean(farm && field && season && field.farm_id === raw.farm_id && season.farm_id === raw.farm_id && season.field_id === raw.field_id)
    asset.value = mapCatalogAssetForUser(raw, {
      farmName: farm?.farm_name,
      fieldName: field?.field_name,
      seasonName: season?.season_name || (season ? `${season.year} ${season.crop}` : undefined),
      verified,
    }, workspace.assets.find(item => item.asset_id === raw.asset_id))
  } catch (cause) {
    if (epoch !== requestEpoch || (cause instanceof Error && cause.name === 'AbortError')) return
    error.value = '所选资产不存在、不在当前授权范围，或就绪状态暂时无法核对。'
  } finally {
    if (epoch === requestEpoch) loading.value = false
  }
}
function openFieldData() {
  if (!asset.value?.scopeVerified) return
  void router.push({ name: ROUTE_NAMES.fieldDetail, params: { fieldId: asset.value.fieldId }, query: { tab: 'data' } })
  closeForViewport()
}

watch(() => route.query.asset, value => { void loadSelection(value) }, { immediate: true })
watch(tabs, value => { if (!value.some(tab => tab.id === activeTab.value)) activeTab.value = 'data' })
onBeforeUnmount(invalidate)
</script>

<style scoped>
.asset-context { background: var(--v2-color-bg-surface); color: var(--v2-color-text-primary); display: flex; flex-direction: column; min-height: 100%; }
.asset-context__header { align-items: center; border-bottom: var(--v2-divider); display: flex; justify-content: space-between; padding: var(--v2-space-4) var(--v2-space-5); }
.asset-context__header > div { display: grid; gap: var(--v2-space-1); }
.asset-context__header span { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.asset-context__header h2 { font: var(--v2-type-section-title); margin: 0; }
.asset-context :deep(.app-tabs) { padding-inline: var(--v2-space-2); }
.asset-context__body { display: grid; gap: var(--v2-space-6); padding: var(--v2-space-5); }
.panel-section { display: grid; gap: var(--v2-space-3); }
.panel-section + .panel-section { border-top: var(--v2-divider); padding-top: var(--v2-space-5); }
.panel-section h3 { font: var(--v2-type-label); margin: 0; }
.panel-section p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.asset-summary { align-items: center; display: flex; gap: var(--v2-space-3); }
.asset-summary > svg { color: var(--v2-color-text-tertiary); }
.asset-summary > span { display: grid; gap: var(--v2-space-1); min-width: 0; }
.asset-summary strong { font: var(--v2-type-label); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.asset-summary small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.scope-list { display: grid; margin: 0; }
.scope-list > div { align-items: baseline; border-bottom: var(--v2-divider); display: grid; gap: var(--v2-space-3); grid-template-columns: minmax(72px, auto) 1fr; padding: var(--v2-space-3) 0; }
.scope-list dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.scope-list dd { font: var(--v2-type-label); margin: 0; text-align: right; }
</style>
