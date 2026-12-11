import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ApiRequestError } from '@/api/client'
import { listImageryAssets } from '@/api/imagery'
import { listSoilSamplePoints } from '@/api/soil'
import { listFarmOperations } from '@/api/farmOperations'
import { listFertilizerRecords } from '@/api/fertilizerRecords'
import { mapAuthorizedResultPresentation } from '@/adapters/resultPresentation'
import { fieldSeasonDisplay, formatFieldArea, mapFieldAssetForUser, mapFieldSoilForUser, mapProductionRecordsForUser } from '@/adapters/farmPresentation'
import type { AuthorizedFieldPresentation, FieldAssetPresentation, ProductionRecordPresentation } from '@/domain/farm'
import type { ResultPresentation } from '@/domain/result'
import type { SoilSamplePoint } from '@/types/soil'
import { useAuthStore } from '@/stores/auth'
import { useContextStore } from '@/stores/context'
import { useWorkspaceStore } from '@/stores/workspace'
import { resolveAuthorizedField, type AuthorizedFieldResolution } from '@/presentation/services/fieldResolution'
import { resolveAuthorizedResultsForField } from '@/presentation/services/resultResolution'
import { resultContextLabels } from './resultContextLabels'
import { handoffId } from './useCrossModuleHandoff'

export type FieldPageError = 'forbidden' | 'not_found' | 'unavailable' | null

export function useFieldPage() {
  const route = useRoute(); const auth = useAuthStore(); const context = useContextStore(); const workspaceStore = useWorkspaceStore()
  const resolution = ref<AuthorizedFieldResolution | null>(null); const assets = ref<FieldAssetPresentation[]>([]); const soilPoints = ref<SoilSamplePoint[]>([]); const records = ref<ProductionRecordPresentation[]>([]); const results = ref<ResultPresentation[]>([])
  const loading = ref(false); const errorKind = ref<FieldPageError>(null); const dataError = ref(''); const recordsError = ref(''); const resultsError = ref(''); const resultLookupCount = ref(0)
  let epoch = 0; let controller: AbortController | null = null
  function scopeKey() { return `${auth.currentUser?.id || ''}:${auth.currentOrg?.id || ''}` }
  function invalidate() { epoch += 1; controller?.abort(); controller = null; workspaceStore.invalidateContextScope() }
  function resetPage() { resolution.value = null; assets.value = []; soilPoints.value = []; records.value = []; results.value = []; dataError.value = ''; recordsError.value = ''; resultsError.value = ''; resultLookupCount.value = 0 }
  async function load() {
    const rawId = route.params.fieldId
    if (typeof rawId !== 'string') { resetPage(); errorKind.value = 'not_found'; return false }
    const preferredSeason = handoffId(route.query, 'season') || (context.selection.fieldId === rawId ? context.selection.seasonId : '')
    invalidate(); resetPage(); const requestEpoch = ++epoch; const scope = scopeKey(); const hydrationToken = context.beginHydration(); context.setRequestedFieldIntent(rawId); controller = new AbortController(); loading.value = true; errorKind.value = null
    try {
      const resolved = await resolveAuthorizedField(rawId, preferredSeason, controller.signal)
      if (requestEpoch !== epoch || scope !== scopeKey() || auth.authStatus !== 'authenticated') return false
      if (!resolved) { errorKind.value = 'not_found'; context.failHydration(hydrationToken, '没有找到授权田块。'); return false }
      const requested = { farmId: resolved.farm.farm_id, fieldId: resolved.field.field_id, seasonId: resolved.selectedSeason?.season_id || '' }
      if (!context.applyAuthorizedWorkspace(hydrationToken, resolved.workspace, requested)) return false
      context.clearRequestedIntent(); workspaceStore.applyResolvedCatalog(resolved.workspace, resolved.field.field_id); resolution.value = resolved
      const capabilities = auth.capabilities
      const query = { farm_id: resolved.farm.farm_id, field_id: resolved.field.field_id, ...(resolved.selectedSeason ? { season_id: resolved.selectedSeason.season_id } : {}) }
      const [imageryOutcome, soilOutcome, operationOutcome, fertilizerOutcome, resultOutcome] = await Promise.allSettled([
        capabilities?.can_view_imagery ? listImageryAssets({ ...query, sort: 'capture_date_desc' }, controller.signal) : Promise.resolve({ assets: [], total: 0 }),
        capabilities?.can_view_soil ? listSoilSamplePoints({ farm_id: query.farm_id, field_id: query.field_id, sort: 'sampled_at_desc', limit: 20, offset: 0 }, controller.signal) : Promise.resolve({ items: [], total: 0, limit: 20, offset: 0 }),
        capabilities?.can_view_cultivation_records ? listFarmOperations({ ...query, limit: 50, offset: 0 }, controller.signal) : Promise.resolve({ items: [], total: 0, limit: 50, offset: 0 }),
        capabilities?.can_view_fertilizer_records ? listFertilizerRecords({ ...query, limit: 50, offset: 0 }, controller.signal) : Promise.resolve({ items: [], total: 0, limit: 50, offset: 0 }),
        capabilities?.can_view_algorithm_results ? resolveAuthorizedResultsForField(query.field_id, controller.signal) : Promise.resolve({ resolved: [], requestCount: 0 }),
      ])
      if (requestEpoch !== epoch || scope !== scopeKey()) return false
      if (imageryOutcome.status === 'fulfilled') {
        const scopedAssets = new Map(resolved.workspace.assets.map(item => [item.asset_id, item]))
        assets.value = imageryOutcome.value.assets.map(item => mapFieldAssetForUser(item, scopedAssets.get(item.asset_id)))
      } else dataError.value = '遥感影像暂时无法加载。'
      soilPoints.value = soilOutcome.status === 'fulfilled' ? soilOutcome.value.items : []
      if (soilOutcome.status === 'rejected') dataError.value = dataError.value || '土壤数据暂时无法加载。'
      const operationItems = operationOutcome.status === 'fulfilled' ? operationOutcome.value.items : []
      const fertilizerItems = fertilizerOutcome.status === 'fulfilled' ? fertilizerOutcome.value.items : []
      if (operationOutcome.status === 'rejected' || fertilizerOutcome.status === 'rejected') recordsError.value = '生产记录暂时无法加载。'
      records.value = mapProductionRecordsForUser(operationItems, fertilizerItems)
      if (resultOutcome.status === 'fulfilled') {
        resultLookupCount.value = resultOutcome.value.requestCount
        results.value = resultOutcome.value.resolved.map(item => mapAuthorizedResultPresentation(item.task, item.response, resultContextLabels(item.task, resolved.workspace))).filter((item): item is ResultPresentation => Boolean(item))
      } else resultsError.value = '成果暂时无法加载。'
      return true
    } catch (cause) {
      if (requestEpoch !== epoch || scope !== scopeKey() || (cause instanceof Error && cause.name === 'AbortError')) return false
      errorKind.value = cause instanceof ApiRequestError && cause.status === 403 ? 'forbidden' : cause instanceof ApiRequestError && cause.status === 404 ? 'not_found' : 'unavailable'
      context.failHydration(hydrationToken, '田块授权解析失败。'); return false
    } finally { if (requestEpoch === epoch) loading.value = false }
  }
  const field = computed<AuthorizedFieldPresentation | null>(() => {
    const current = resolution.value; if (!current) return null
    const season = fieldSeasonDisplay(current.field.field_id, current.workspace, current.selectedSeason?.season_id)
    return { fieldId: current.field.field_id, farmId: current.farm.farm_id, name: current.field.field_name || current.detail.name, farmName: current.farm.farm_name, areaLabel: formatFieldArea(current.detail.area_mu ?? current.field.area_mu), seasonLabel: season.label, seasonCount: season.count, assets: assets.value, soil: mapFieldSoilForUser(current.detail, soilPoints.value), records: records.value, results: results.value }
  })
  const soil = computed(() => resolution.value ? mapFieldSoilForUser(resolution.value.detail, soilPoints.value) : null)
  watch([() => route.params.fieldId, () => auth.requestEpoch], () => { void load() }, { immediate: true })
  watch(() => context.selection.seasonId, (seasonId) => {
    const current = resolution.value
    if (!current || context.selection.fieldId !== route.params.fieldId) return
    if (seasonId !== (current.selectedSeason?.season_id || '')) void load()
  })
  onBeforeUnmount(invalidate)
  return { field, resolution, assets, soil, records, results, loading, errorKind, dataError, recordsError, resultsError, resultLookupCount, load, invalidate }
}
