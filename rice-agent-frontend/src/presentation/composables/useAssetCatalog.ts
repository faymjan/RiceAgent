import { computed, onBeforeUnmount, ref } from 'vue'
import type { UserSemanticStatus } from '@/domain/status'
import { loadAuthorizedAssetCatalog, type AssetCatalogServices } from '@/presentation/services/assetCatalog'

export function useAssetCatalog(services?: AssetCatalogServices) {
  const items = ref<Awaited<ReturnType<typeof loadAuthorizedAssetCatalog>>['items']>([])
  const farms = ref<Awaited<ReturnType<typeof loadAuthorizedAssetCatalog>>['farms']>([])
  const fields = ref<Awaited<ReturnType<typeof loadAuthorizedAssetCatalog>>['fields']>([])
  const seasons = ref<Awaited<ReturnType<typeof loadAuthorizedAssetCatalog>>['seasons']>([])
  const loading = ref(false)
  const error = ref('')
  const readinessFailureCount = ref(0)
  const farmFilter = ref('')
  const fieldFilter = ref('')
  const modalityFilter = ref('')
  const readinessFilter = ref<UserSemanticStatus | ''>('')
  const dateFrom = ref('')
  const dateTo = ref('')
  let requestEpoch = 0
  let controller: AbortController | null = null

  const filteredItems = computed(() => items.value.filter(item => {
    if (farmFilter.value && item.farmId !== farmFilter.value) return false
    if (fieldFilter.value && item.fieldId !== fieldFilter.value) return false
    if (modalityFilter.value && item.modality !== modalityFilter.value) return false
    if (readinessFilter.value && item.status !== readinessFilter.value) return false
    if (dateFrom.value && item.captureDate < dateFrom.value) return false
    if (dateTo.value && item.captureDate > dateTo.value) return false
    return true
  }))
  const modalityOptions = computed(() => [...new Set(items.value.map(item => item.modality))].sort())

  function invalidate() {
    requestEpoch += 1
    controller?.abort()
    controller = null
  }
  async function load() {
    invalidate()
    const epoch = requestEpoch
    controller = new AbortController()
    loading.value = true
    error.value = ''
    try {
      const result = await loadAuthorizedAssetCatalog(controller.signal, services)
      if (epoch !== requestEpoch) return false
      items.value = result.items
      farms.value = result.farms
      fields.value = result.fields
      seasons.value = result.seasons
      readinessFailureCount.value = result.readinessFailureCount
      return true
    } catch (cause) {
      if (epoch !== requestEpoch || (cause instanceof Error && cause.name === 'AbortError')) return false
      items.value = []
      farms.value = []
      fields.value = []
      seasons.value = []
      readinessFailureCount.value = 0
      error.value = '数据目录暂时无法加载。为避免混淆授权范围，当前未展示缓存资产。'
      return false
    } finally {
      if (epoch === requestEpoch) loading.value = false
    }
  }
  function clearFilters() {
    farmFilter.value = ''
    fieldFilter.value = ''
    modalityFilter.value = ''
    readinessFilter.value = ''
    dateFrom.value = ''
    dateTo.value = ''
  }
  onBeforeUnmount(invalidate)
  return {
    items, filteredItems, farms, fields, seasons, loading, error, readinessFailureCount,
    farmFilter, fieldFilter, modalityFilter, readinessFilter, dateFrom, dateTo, modalityOptions,
    load, invalidate, clearFilters,
  }
}
