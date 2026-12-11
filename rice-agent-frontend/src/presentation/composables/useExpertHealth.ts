import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { mapExpertAvailability } from '@/adapters/expert'
import type { ExpertToolAvailability } from '@/domain/expert'
import { EXPERT_TOOL_CONFIGS, EXPERT_TOOL_KEYS } from '@/presentation/config/expertToolConfigs'
import { expertToolServices, type ExpertToolServices } from '@/presentation/services/expertTools'
import { useAuthStore } from '@/stores/auth'

export function useExpertHealth(services: Pick<ExpertToolServices, 'getHealth' | 'getMetadata'> = expertToolServices) {
  const auth = useAuthStore(); const loading = ref(true); const error = ref(''); const items = ref<Record<string, ExpertToolAvailability>>({})
  let epoch = 0; let controller: AbortController | null = null
  async function load() {
    const requestEpoch = ++epoch; controller?.abort(); controller = new AbortController(); loading.value = true; error.value = ''
    const [healthOutcome, metadataOutcomes] = await Promise.all([
      services.getHealth(controller.signal).then(value => ({ status: 'fulfilled' as const, value })).catch(reason => ({ status: 'rejected' as const, reason })),
      Promise.all(EXPERT_TOOL_KEYS.map(key => services.getMetadata(EXPERT_TOOL_CONFIGS[key].algorithmKey, controller!.signal).then(value => ({ key, status: 'fulfilled' as const, value })).catch(reason => ({ key, status: 'rejected' as const, reason })))),
    ])
    if (requestEpoch !== epoch || auth.authStatus !== 'authenticated') return
    const healthServices = healthOutcome.status === 'fulfilled' ? healthOutcome.value.services : []
    items.value = Object.fromEntries(metadataOutcomes.map(outcome => {
      const config = EXPERT_TOOL_CONFIGS[outcome.key]
      const metadata = outcome.status === 'fulfilled' ? outcome.value : null
      const service = healthServices.find(item => item.key === config.serviceKey)
      return [outcome.key, mapExpertAvailability(config, metadata, service)]
    }))
    if (healthOutcome.status === 'rejected') error.value = '专业工具状态暂时无法加载。'
    loading.value = false
  }
  function invalidate() { epoch += 1; controller?.abort(); controller = null }
  const allLoaded = computed(() => EXPERT_TOOL_KEYS.every(key => Boolean(items.value[key])))
  watch(() => auth.requestEpoch, () => { void load() })
  onMounted(() => { void load() }); onBeforeUnmount(invalidate)
  return { loading, error, items, allLoaded, load, invalidate }
}
