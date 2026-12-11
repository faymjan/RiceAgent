import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ApiRequestError } from '@/api/client'
import { getAgentWorkspaceContext } from '@/api/agentWorkspace'
import { mapAuthorizedResultPresentation } from '@/adapters/resultPresentation'
import type { ResultPresentation } from '@/domain/result'
import { useAuthStore } from '@/stores/auth'
import { resolveAuthorizedResultsPage, type ResultResolutionServices } from '@/presentation/services/resultResolution'
import { resultContextLabels } from './resultContextLabels'

interface ResultsCacheEntry { results: ResultPresentation[]; totalTasks: number; requestCount: number }

export function useResults(services?: ResultResolutionServices) {
  const authStore = useAuthStore()
  const results = ref<ResultPresentation[]>([])
  const loading = ref(false)
  const error = ref('')
  const page = ref(1)
  const totalTasks = ref(0)
  const requestCount = ref(0)
  const cache = new Map<string, ResultsCacheEntry>()
  let epoch = 0
  let controller: AbortController | null = null

  function scopeKey() { return `${authStore.currentUser?.id || ''}:${authStore.currentOrg?.id || ''}` }
  function isCurrent(requestEpoch: number, scope: string) {
    return requestEpoch === epoch && authStore.authStatus === 'authenticated' && scope === scopeKey()
  }

  function invalidate() {
    epoch += 1
    controller?.abort()
    controller = null
    cache.clear()
  }

  async function load(nextPage = page.value, force = false) {
    const safePage = Math.max(1, Math.trunc(nextPage) || 1)
    const scope = scopeKey()
    const cacheKey = `${scope}:${safePage}`
    if (!force && cache.has(cacheKey)) {
      const cached = cache.get(cacheKey)!
      results.value = cached.results
      totalTasks.value = cached.totalTasks
      requestCount.value = cached.requestCount
      page.value = safePage
      return true
    }
    invalidate()
    const requestEpoch = ++epoch
    controller = new AbortController()
    loading.value = true
    error.value = ''
    try {
      const [resolved, context] = await Promise.all([
        resolveAuthorizedResultsPage(safePage, controller.signal, services),
        getAgentWorkspaceContext({}, controller.signal),
      ])
      if (!isCurrent(requestEpoch, scope)) return false
      const mapped = resolved.resolved
        .map(item => mapAuthorizedResultPresentation(item.task, item.response, resultContextLabels(item.task, context)))
        .filter((item): item is ResultPresentation => Boolean(item))
      const entry = { results: mapped, totalTasks: resolved.totalTasks, requestCount: resolved.requestCount + 1 }
      cache.set(cacheKey, entry)
      results.value = mapped
      totalTasks.value = resolved.totalTasks
      requestCount.value = entry.requestCount
      page.value = safePage
      return true
    } catch (cause) {
      if (!isCurrent(requestEpoch, scope) || (cause instanceof Error && cause.name === 'AbortError')) return false
      error.value = cause instanceof ApiRequestError && cause.status === 403
        ? '当前账号无权查看此范围内的成果。'
        : '成果暂时无法加载，请稍后重试。'
      results.value = []
      return false
    } finally {
      if (requestEpoch === epoch) loading.value = false
    }
  }

  watch(() => authStore.requestEpoch, () => { invalidate(); if (authStore.authStatus === 'authenticated') void load(1, true) })
  onMounted(() => { void load() })
  onBeforeUnmount(invalidate)
  return { results, loading, error, page, totalTasks, requestCount, load, invalidate }
}
