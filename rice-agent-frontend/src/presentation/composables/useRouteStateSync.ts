import { watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useRoute, useRouter } from 'vue-router'
import { isSafeEntityId } from '@/router/access'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useAuthStore } from '@/stores/auth'
import { useContextStore } from '@/stores/context'
import { useConversationStore } from '@/stores/conversation'
import { useWorkspaceStore } from '@/stores/workspace'
import { handoffId } from './useCrossModuleHandoff'

export function useRouteStateSync() {
  const route = useRoute()
  const router = useRouter()
  const authStore = useAuthStore()
  const contextStore = useContextStore()
  const conversationStore = useConversationStore()
  const workspaceStore = useWorkspaceStore()
  const { authStatus } = storeToRefs(authStore)
  const { routeRequest } = storeToRefs(conversationStore)

  watch(
    [authStatus, () => route.name, () => route.params.conversationId],
    ([status, routeName, conversationId]) => {
      if (status !== 'authenticated') return
      if (routeName === ROUTE_NAMES.assistant) {
        conversationStore.clearActiveSelection()
        return
      }
      if (routeName !== ROUTE_NAMES.assistantConversation) return
      if (!isSafeEntityId(conversationId) || !conversationStore.selectConversationFromRoute(conversationId)) {
        conversationStore.clearActiveSelection()
        void router.replace({ name: ROUTE_NAMES.assistant })
      }
    },
    { immediate: true },
  )

  watch(
    () => routeRequest.value.sequence,
    () => {
      if (authStatus.value !== 'authenticated') return
      const id = routeRequest.value.conversationId
      if (!id) {
        if (route.name !== ROUTE_NAMES.assistant) void router.push({ name: ROUTE_NAMES.assistant })
        return
      }
      if (!isSafeEntityId(id)) return
      if (route.name === ROUTE_NAMES.assistantConversation && route.params.conversationId === id) return
      void router.push({ name: ROUTE_NAMES.assistantConversation, params: { conversationId: id } })
    },
  )

  watch(
    [() => route.name, () => route.params.fieldId],
    ([routeName, fieldId]) => {
      if (routeName === ROUTE_NAMES.fieldDetail && isSafeEntityId(fieldId)) {
        contextStore.setRequestedFieldIntent(fieldId)
      } else {
        contextStore.clearRequestedIntent()
      }
    },
    { immediate: true },
  )

  async function restoreHandoffContext() {
    if (authStatus.value !== 'authenticated') return
    const fieldId = handoffId(route.query, 'field')
    const farmId = handoffId(route.query, 'farm')
    const seasonId = handoffId(route.query, 'season')
    // A Field route owns its own season hydration. Do not start a competing
    // workspace request for a season-only query, which could invalidate the
    // Field page's authorization-bound resolver.
    if (!fieldId && !farmId) return
    await workspaceStore.refreshCatalog()
    if (authStatus.value !== 'authenticated') return
    if (farmId && !contextStore.selectFarm(farmId)) return
    if (fieldId && !contextStore.selectField(fieldId)) return
    if (seasonId && !contextStore.selectSeason(seasonId)) return
    await workspaceStore.refreshCatalog()
  }

  watch(
    [authStatus, () => route.name, () => route.query.field, () => route.query.farm, () => route.query.season],
    () => { void restoreHandoffContext() },
    { immediate: true },
  )
}
