import { computed, ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'

const enabled = ref(false)
let loadedScope = ''

export function useExpertMode() {
  const auth = useAuthStore()
  const scope = computed(() => auth.authStatus === 'authenticated' ? `${auth.currentUser?.id ?? ''}:${auth.currentOrg?.id ?? ''}` : '')
  const storageKey = computed(() => scope.value ? `rice_agent_expert_mode_v2:${scope.value}` : '')

  function restore() {
    if (loadedScope === scope.value) return
    loadedScope = scope.value
    enabled.value = Boolean(storageKey.value && localStorage.getItem(storageKey.value) === 'enabled')
  }

  function setEnabled(value: boolean) {
    restore()
    enabled.value = value
    if (!storageKey.value) return
    if (value) localStorage.setItem(storageKey.value, 'enabled')
    else localStorage.removeItem(storageKey.value)
  }

  restore()
  watch(scope, restore)
  return { enabled, setEnabled, toggle: () => setEnabled(!enabled.value) }
}
