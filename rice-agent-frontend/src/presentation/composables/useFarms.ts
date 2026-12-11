import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { getAgentWorkspaceContext } from '@/api/agentWorkspace'
import { groupAuthorizedFarms } from '@/adapters/farmPresentation'
import type { FarmGroupPresentation } from '@/domain/farm'
import { useAuthStore } from '@/stores/auth'

export function useFarms(loadWorkspace = getAgentWorkspaceContext) {
  const auth = useAuthStore()
  const groups = ref<FarmGroupPresentation[]>([])
  const loading = ref(false)
  const error = ref('')
  let epoch = 0
  let controller: AbortController | null = null
  function scopeKey() { return `${auth.currentUser?.id || ''}:${auth.currentOrg?.id || ''}` }
  function invalidate() { epoch += 1; controller?.abort(); controller = null; groups.value = [] }
  async function load() {
    invalidate(); const requestEpoch = ++epoch; const scope = scopeKey(); controller = new AbortController(); loading.value = true; error.value = ''
    try {
      const workspace = await loadWorkspace({}, controller.signal)
      if (requestEpoch !== epoch || scope !== scopeKey() || auth.authStatus !== 'authenticated') return false
      groups.value = groupAuthorizedFarms(workspace)
      return true
    } catch (cause) {
      if (requestEpoch !== epoch || scope !== scopeKey() || (cause instanceof Error && cause.name === 'AbortError')) return false
      error.value = '农田信息暂时无法加载，请稍后重试。'; return false
    } finally { if (requestEpoch === epoch) loading.value = false }
  }
  watch(() => auth.requestEpoch, () => { if (auth.authStatus === 'authenticated') void load(); else invalidate() })
  onMounted(() => { void load() }); onBeforeUnmount(invalidate)
  return { groups, loading, error, load, invalidate }
}
