import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import type { UserOrganizationScope } from '@/domain/auth'
import { getAgentWorkspaceContext } from '@/api/agentWorkspace'
import { ApiRequestError } from '@/api/client'
import type { AgentWorkspaceContext } from '@/types/agentWorkspace'
import { useContextStore } from './context'

const emptyCatalog = (): AgentWorkspaceContext => ({ farms: [], fields: [], seasons: [], assets: [], recent_results: [], recent_tasks: [] })

export interface WorkspaceStoreServices {
  loadContext: typeof getAgentWorkspaceContext
}

const defaultServices: WorkspaceStoreServices = { loadContext: getAgentWorkspaceContext }

function sameScope(a: UserOrganizationScope | null, b: UserOrganizationScope | null) {
  return Boolean(a && b && a.userId === b.userId && a.orgId === b.orgId)
}

export const useWorkspaceStore = defineStore('workspace', () => {
  const ownerScope = ref<UserOrganizationScope | null>(null)
  const catalog = ref<AgentWorkspaceContext>(emptyCatalog())
  const loading = ref(false)
  const error = ref('')
  const selectedEvidence = ref<Array<Record<string, unknown>>>([])
  const activeSupportingContext = ref<Record<string, unknown> | null>(null)
  const invalidationMarker = ref(0)
  const requestEpoch = ref(0)
  let controller: AbortController | null = null

  const assets = computed(() => catalog.value.assets)
  const existingResults = computed(() => catalog.value.recent_results)
  const recentTasks = computed(() => catalog.value.recent_tasks)

  function invalidateRequests() {
    requestEpoch.value += 1
    controller?.abort()
    controller = null
    invalidationMarker.value += 1
  }

  function clearCatalog() {
    catalog.value = emptyCatalog()
    selectedEvidence.value = []
    activeSupportingContext.value = null
    loading.value = false
    error.value = ''
  }

  function invalidateContextScope() {
    invalidateRequests()
    clearCatalog()
  }

  function applyResolvedCatalog(response: AgentWorkspaceContext, expectedFieldId: string): boolean {
    const context = useContextStore()
    if (!ownerScope.value || context.currentField?.field_id !== expectedFieldId) return false
    if (!response.fields.some(item => item.field_id === expectedFieldId)) return false
    catalog.value = response
    invalidationMarker.value += 1
    return true
  }

  function setOwnerScope(next: UserOrganizationScope) {
    if (sameScope(ownerScope.value, next)) return
    invalidateRequests()
    clearCatalog()
    ownerScope.value = { ...next }
  }

  async function refreshCatalog(services: WorkspaceStoreServices = defaultServices): Promise<boolean> {
    const scopeAtStart = ownerScope.value ? { ...ownerScope.value } : null
    if (!scopeAtStart) return false
    invalidateRequests()
    const epoch = requestEpoch.value
    const context = useContextStore()
    const hydrationToken = context.beginHydration()
    const requested = { ...context.selection }
    controller = new AbortController()
    loading.value = true
    error.value = ''
    try {
      const response = await services.loadContext({
        farm_id: requested.farmId || undefined,
        field_id: requested.fieldId || undefined,
        season_id: requested.seasonId || undefined,
      }, controller.signal)
      if (epoch !== requestEpoch.value || !sameScope(ownerScope.value, scopeAtStart)) return false
      if (!context.applyAuthorizedWorkspace(hydrationToken, response, requested)) return false
      catalog.value = response
      if (!requested.farmId && response.farms.length === 1 && context.selectFarm(response.farms[0].farm_id)) {
        return refreshCatalog(services)
      }
      return true
    } catch (cause) {
      if (epoch !== requestEpoch.value || !sameScope(ownerScope.value, scopeAtStart)) return false
      const message = cause instanceof ApiRequestError && cause.status === 403
        ? '当前账号没有查看所选生产范围的权限。请返回并选择有权限的生产范围。'
        : '上下文加载失败，请稍后重试。'
      clearCatalog()
      error.value = message
      context.failHydration(hydrationToken, message)
      return false
    } finally {
      if (epoch === requestEpoch.value) loading.value = false
    }
  }

  async function changeFarm(farmId: string, services: WorkspaceStoreServices = defaultServices) {
    const context = useContextStore()
    if (!context.selectFarm(farmId)) return false
    return refreshCatalog(services)
  }

  async function changeField(fieldId: string, services: WorkspaceStoreServices = defaultServices) {
    const context = useContextStore()
    if (!context.selectField(fieldId)) return false
    return refreshCatalog(services)
  }

  async function changeSeason(seasonId: string, services: WorkspaceStoreServices = defaultServices) {
    const context = useContextStore()
    if (!context.selectSeason(seasonId)) return false
    return refreshCatalog(services)
  }

  function clearScopedState() {
    invalidateRequests()
    clearCatalog()
    ownerScope.value = null
  }

  return {
    ownerScope, catalog, assets, existingResults, recentTasks, selectedEvidence, activeSupportingContext,
    loading, error, invalidationMarker, requestEpoch,
    setOwnerScope, refreshCatalog, changeFarm, changeField, changeSeason, invalidateRequests, invalidateContextScope, applyResolvedCatalog, clearScopedState,
  }
})
