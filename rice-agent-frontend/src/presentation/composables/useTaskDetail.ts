import { onBeforeUnmount, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { ApiRequestError } from '@/api/client'
import { getAlgorithmRegistryTask, getAlgorithmRegistryTaskResult } from '@/api/algorithms'
import { getAgentWorkspaceContext } from '@/api/agentWorkspace'
import { mapAuthorizedResultPresentation } from '@/adapters/resultPresentation'
import { mapTaskForUser } from '@/adapters/taskPresentation'
import type { TaskPresentation } from '@/domain/task'
import { isSafeEntityId } from '@/router/access'
import { useAuthStore } from '@/stores/auth'
import { resultContextLabels } from './resultContextLabels'

export function useTaskDetail() {
  const route = useRoute()
  const authStore = useAuthStore()
  const task = ref<TaskPresentation | null>(null)
  const loading = ref(false)
  const errorKind = ref<DetailErrorKind>(null)
  let epoch = 0
  let controller: AbortController | null = null
  type DetailErrorKind = 'forbidden' | 'not_found' | 'unavailable' | null

  function scopeKey() { return `${authStore.currentUser?.id || ''}:${authStore.currentOrg?.id || ''}` }
  function invalidate() { epoch += 1; controller?.abort(); controller = null }
  async function load() {
    const rawId = route.params.taskId
    if (!isSafeEntityId(rawId) || !String(rawId).startsWith('alg_task_')) { task.value = null; errorKind.value = 'not_found'; return false }
    invalidate()
    const requestEpoch = ++epoch
    const scope = scopeKey()
    controller = new AbortController()
    loading.value = true
    errorKind.value = null
    task.value = null
    try {
      const [rawTask, context] = await Promise.all([
        getAlgorithmRegistryTask(String(rawId), controller.signal),
        getAgentWorkspaceContext({}, controller.signal),
      ])
      if (requestEpoch !== epoch || scope !== scopeKey() || authStore.authStatus !== 'authenticated') return false
      let result = null
      if (['finished', 'success', 'result_ingested'].includes(String(rawTask.status).toLowerCase())) {
        try {
          const response = await getAlgorithmRegistryTaskResult(rawTask.task_id, controller.signal)
          if (requestEpoch !== epoch || scope !== scopeKey()) return false
          result = mapAuthorizedResultPresentation(rawTask, response, resultContextLabels(rawTask, context))
        } catch (cause) {
          // A completed execution may legitimately have no registered, readable result.
          // Preserve the task detail while every other result error remains fail-closed.
          if (!(cause instanceof ApiRequestError && cause.status === 404)) throw cause
        }
      }
      task.value = mapTaskForUser(rawTask, result, resultContextLabels(rawTask, context))
      return true
    } catch (cause) {
      if (requestEpoch !== epoch || scope !== scopeKey() || (cause instanceof Error && cause.name === 'AbortError')) return false
      errorKind.value = cause instanceof ApiRequestError && cause.status === 403 ? 'forbidden' : cause instanceof ApiRequestError && cause.status === 404 ? 'not_found' : 'unavailable'
      return false
    } finally {
      if (requestEpoch === epoch) loading.value = false
    }
  }
  watch([() => route.params.taskId, () => authStore.requestEpoch], () => { void load() }, { immediate: true })
  onBeforeUnmount(invalidate)
  return { task, loading, errorKind, load, invalidate }
}
