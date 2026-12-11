import type { AgentToolKey } from '@/api/agentRouting'
import { onBeforeUnmount, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { useAuthStore } from '@/stores/auth'
import { useContextStore } from '@/stores/context'
import { useConversationStore } from '@/stores/conversation'
import { useWorkspaceStore } from '@/stores/workspace'
import {
  blockedAssistantExecution,
  failedAssistantExecution,
  mapAssistantExecution,
  pendingAssistantExecution,
} from '@/adapters/assistantExecution'
import { resolveAuthorizedAssistantResult } from '@/adapters/assistantResult'
import { executeAssistantIntent, type AssistantExecutionTransport } from '@/presentation/services/assistantExecution'

export function useAssistantExecution(transport?: AssistantExecutionTransport) {
  const authStore = useAuthStore()
  const contextStore = useContextStore()
  const conversationStore = useConversationStore()
  const workspaceStore = useWorkspaceStore()
  const { activeConversationId } = storeToRefs(conversationStore)
  let epoch = 0
  const inFlight = new Set<string>()

  function scopeKey() {
    return [
      authStore.currentUser?.id,
      authStore.currentOrg?.id,
      contextStore.selection.farmId,
      contextStore.selection.fieldId,
      contextStore.selection.seasonId,
    ].join(':')
  }

  function invalidate() { epoch += 1 }

  async function executeForMessage(
    conversationId: string,
    messageId: string,
    query: string,
    options: { requestedTool?: string; executionFreshness?: 'REUSE_ALLOWED' | 'FRESH_REQUIRED' } = {},
  ) {
    if (options.requestedTool && !['rgb_fertilization', 'multispectral_fertilization', 'satellite_fertilization', 'cultivation', 'phenology'].includes(options.requestedTool)) return false
    const inFlightKey = `${conversationId}:${messageId}`
    if (inFlight.has(inFlightKey)) return false
    inFlight.add(inFlightKey)
    const requestEpoch = ++epoch
    const capturedScope = scopeKey()
    const current = () => requestEpoch === epoch
      && activeConversationId.value === conversationId
      && capturedScope === scopeKey()
      && authStore.authStatus === 'authenticated'

    conversationStore.patchMessage(conversationId, messageId, message => { message.assistantExecution = pendingAssistantExecution(query) })
    try {
      const outcome = await executeAssistantIntent({
        query,
        farmId: contextStore.selection.farmId,
        fieldId: contextStore.selection.fieldId,
        seasonId: contextStore.selection.seasonId,
        assetIds: workspaceStore.assets.map(asset => asset.asset_id),
        requestedTool: options.requestedTool as AgentToolKey | undefined,
        executionFreshness: options.executionFreshness,
      }, transport)
      if (!current()) return false
      if (outcome.kind === 'asset_selection_required') {
        conversationStore.patchMessage(conversationId, messageId, message => { message.assistantExecution = blockedAssistantExecution(outcome.message) })
        return true
      }

      const presentation = mapAssistantExecution(outcome.response, query)
      conversationStore.patchMessage(conversationId, messageId, message => { message.assistantExecution = presentation })
      const reused = ['REUSE_EXISTING_RESULT', 'READ_EXISTING_RESULT'].includes(outcome.response.orchestration_decision?.decision_type || '')
        ? outcome.response.orchestration_decision?.existing_result
        : null
      if (reused) {
        let result = resolveAuthorizedAssistantResult(workspaceStore.existingResults, {
          taskIds: [reused.task_id],
          resultIds: [reused.result_id],
        })
        if (!result) {
          await workspaceStore.refreshCatalog()
          if (!current()) return false
          result = resolveAuthorizedAssistantResult(workspaceStore.existingResults, {
            taskIds: [reused.task_id],
            resultIds: [reused.result_id],
          })
        }
        if (result) conversationStore.patchMessage(conversationId, messageId, message => { message.assistantResult = result })
        return true
      }
      if (outcome.response.task_type === 'KNOWLEDGE_QA' || !outcome.response.task_ids.length || !outcome.response.result_ids.length) return true

      await workspaceStore.refreshCatalog()
      if (!current()) return false
      const result = resolveAuthorizedAssistantResult(workspaceStore.existingResults, {
        taskIds: outcome.response.task_ids,
        resultIds: outcome.response.result_ids,
      })
      if (result) conversationStore.patchMessage(conversationId, messageId, message => { message.assistantResult = result })
      return true
    } catch {
      if (!current()) return false
      conversationStore.patchMessage(conversationId, messageId, message => { message.assistantExecution = failedAssistantExecution() })
      return false
    } finally {
      inFlight.delete(inFlightKey)
    }
  }

  watch([activeConversationId, () => scopeKey(), () => authStore.requestEpoch], invalidate)
  onBeforeUnmount(invalidate)
  return { executeForMessage, invalidate }
}
