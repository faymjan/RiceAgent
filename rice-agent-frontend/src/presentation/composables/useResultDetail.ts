import { onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ApiRequestError } from '@/api/client'
import { getAgentWorkspaceContext } from '@/api/agentWorkspace'
import { mapAuthorizedResultPresentation } from '@/adapters/resultPresentation'
import type { ResultPresentation } from '@/domain/result'
import type { SpatialWorkspacePresentation } from '@/domain/spatial'
import { mapSpatialFallback } from '@/adapters/spatial'
import { isSafeEntityId } from '@/router/access'
import { useAuthStore } from '@/stores/auth'
import { resolveAuthorizedResultById, type ResultResolutionServices } from '@/presentation/services/resultResolution'
import { resultContextLabels } from './resultContextLabels'

export type DetailErrorKind = 'forbidden' | 'not_found' | 'unavailable' | null

export function useResultDetail(services?: ResultResolutionServices) {
  const route = useRoute()
  const authStore = useAuthStore()
  const result = ref<ResultPresentation | null>(null)
  const loading = ref(false)
  const errorKind = ref<DetailErrorKind>(null)
  const spatial = ref<SpatialWorkspacePresentation | null>(null)
  const spatialLoading = ref(false)
  let epoch = 0
  let controller: AbortController | null = null

  function scopeKey() { return `${authStore.currentUser?.id || ''}:${authStore.currentOrg?.id || ''}` }
  function invalidate() { epoch += 1; controller?.abort(); controller = null }

  async function load() {
    const rawId = route.params.resultId
    if (!isSafeEntityId(rawId) || !String(rawId).startsWith('alg_result_')) {
      result.value = null
      spatial.value = null
      spatialLoading.value = false
      errorKind.value = 'not_found'
      return false
    }
    invalidate()
    const requestEpoch = ++epoch
    const scope = scopeKey()
    controller = new AbortController()
    loading.value = true
    errorKind.value = null
    result.value = null
    spatial.value = null
    spatialLoading.value = false
    try {
      const [resolved, context] = await Promise.all([
        resolveAuthorizedResultById(String(rawId), controller.signal, services),
        getAgentWorkspaceContext({}, controller.signal),
      ])
      if (requestEpoch !== epoch || scope !== scopeKey() || authStore.authStatus !== 'authenticated') return false
      if (!resolved) { errorKind.value = 'not_found'; return false }
      const mapped = mapAuthorizedResultPresentation(resolved.task, resolved.response, resultContextLabels(resolved.task, context))
      if (!mapped) { errorKind.value = 'not_found'; return false }
      result.value = mapped
      loading.value = false
      if (mapped.spatialType !== 'none') {
        // P4 Freeze: endpoint metadata is not an approved real map-artifact fixture.
        // Keep the readable result, but do not turn it into a rendered map.
        spatial.value = { resultType: mapped.spatialType, artifact: null, fallback: mapSpatialFallback('ARTIFACT_NOT_RENDERABLE', false), diagnostics: [] }
      }
      return true
    } catch (cause) {
      if (requestEpoch !== epoch || scope !== scopeKey() || (cause instanceof Error && cause.name === 'AbortError')) return false
      errorKind.value = cause instanceof ApiRequestError && cause.status === 403 ? 'forbidden' : cause instanceof ApiRequestError && cause.status === 404 ? 'not_found' : 'unavailable'
      return false
    } finally {
      if (requestEpoch === epoch) loading.value = false
    }
  }

  watch([() => route.params.resultId, () => authStore.requestEpoch], () => { void load() }, { immediate: true })
  onBeforeUnmount(invalidate)
  return { result, loading, errorKind, spatial, spatialLoading, load, invalidate }
}
