import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { listAlgorithmRegistryTasks } from '@/api/algorithms'
import { getAgentWorkspaceContext } from '@/api/agentWorkspace'
import { mapTaskForUser } from '@/adapters/taskPresentation'
import type { TaskPresentation } from '@/domain/task'
import { useAuthStore } from '@/stores/auth'
import { resultContextLabels } from './resultContextLabels'

const TASK_PAGE_SIZE = 20

export function useTasks() {
  const authStore = useAuthStore()
  const tasks = ref<TaskPresentation[]>([])
  const loading = ref(false)
  const error = ref('')
  const page = ref(1)
  const total = ref(0)
  let epoch = 0
  let controller: AbortController | null = null

  function scopeKey() { return `${authStore.currentUser?.id || ''}:${authStore.currentOrg?.id || ''}` }
  function invalidate() { epoch += 1; controller?.abort(); controller = null }
  async function load(nextPage = page.value) {
    invalidate()
    const requestEpoch = ++epoch
    const scope = scopeKey()
    const safePage = Math.max(1, Math.trunc(nextPage) || 1)
    controller = new AbortController()
    loading.value = true
    error.value = ''
    try {
      const [response, context] = await Promise.all([
        listAlgorithmRegistryTasks({ limit: TASK_PAGE_SIZE, offset: (safePage - 1) * TASK_PAGE_SIZE }, controller.signal),
        getAgentWorkspaceContext({}, controller.signal),
      ])
      if (requestEpoch !== epoch || scope !== scopeKey() || authStore.authStatus !== 'authenticated') return false
      tasks.value = response.items.map(task => mapTaskForUser(task, null, resultContextLabels(task, context)))
      total.value = response.total
      page.value = safePage
      return true
    } catch (cause) {
      if (requestEpoch !== epoch || scope !== scopeKey() || (cause instanceof Error && cause.name === 'AbortError')) return false
      error.value = '任务记录暂时无法加载，请稍后重试。'
      tasks.value = []
      return false
    } finally {
      if (requestEpoch === epoch) loading.value = false
    }
  }
  watch(() => authStore.requestEpoch, () => { invalidate(); if (authStore.authStatus === 'authenticated') void load(1) })
  onMounted(() => { void load() })
  onBeforeUnmount(invalidate)
  return { tasks, loading, error, page, total, load, invalidate, pageSize: TASK_PAGE_SIZE }
}
