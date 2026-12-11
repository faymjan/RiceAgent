import { computed, onBeforeUnmount, watch } from 'vue'
import { storeToRefs } from 'pinia'
import { ApiRequestError } from '@/api/client'
import { searchWebEvidence } from '@/api/webEvidence'
import type { RuleAwareResult, RuleAwareStreamStep } from '@/api/ruleAware'
import type { ChatFileInfo, WebEvidenceResult } from '@/types/api'
import type { ChatMessage, ThinkingStepStatus } from '@/types/chat'
import { formatFieldContextForPrompt } from '@/types/fieldContext'
import { makeId, nowStr } from '@/types/chat'
import { useAuthStore } from '@/stores/auth'
import { useContextStore } from '@/stores/context'
import { useConversationStore } from '@/stores/conversation'
import { runRuleAwareConversation, type RuleAwareConversationTransport } from '@/presentation/services/ruleAwareConversation'

export interface AssistantConversationServices {
  conversationTransport?: RuleAwareConversationTransport
  webSearch?: typeof searchWebEvidence
}

export interface AssistantAnswerCompletion {
  conversationId: string
  assistantMessageId: string
  query: string
  result: RuleAwareResult
}

function userError(cause: unknown): string {
  if (cause instanceof ApiRequestError && cause.status === 403) return '当前账号不能访问所选田块或数据，请重新选择。'
  if (cause instanceof ApiRequestError && cause.status === 404) return '当前选择已不可用，请刷新上下文后重试。'
  return '这次回答没有完成，请稍后重试。'
}

export function useAssistantConversation(services: AssistantConversationServices = {}) {
  const authStore = useAuthStore()
  const contextStore = useContextStore()
  const conversationStore = useConversationStore()
  const { activeConversationId, activeConversation, draft } = storeToRefs(conversationStore)
  let controller: AbortController | null = null
  let requestEpoch = 0
  let requestConversationId: string | null = null

  const pending = computed(() => Boolean(activeConversation.value?.messages.some(message => message.loading)))
  const contextKey = computed(() => [
    contextStore.ownerScope?.userId,
    contextStore.ownerScope?.orgId,
    contextStore.selection.farmId,
    contextStore.selection.fieldId,
    contextStore.selection.seasonId,
  ].join(':'))

  function isCurrent(epoch: number, conversationId: string, capturedContext: string) {
    return epoch === requestEpoch
      && authStore.authStatus === 'authenticated'
      && activeConversationId.value === conversationId
      && contextKey.value === capturedContext
  }

  function patch(conversationId: string, messageId: string, patcher: (message: ChatMessage) => void) {
    conversationStore.patchMessage(conversationId, messageId, patcher)
  }

  function applyStep(conversationId: string, messageId: string, step: RuleAwareStreamStep) {
    patch(conversationId, messageId, message => {
      const steps = message.thinkingSteps ?? []
      const existing = steps.find(item => item.id === step.id)
      if (existing) Object.assign(existing, { label: step.label, status: step.status as ThinkingStepStatus, detail: step.detail })
      else steps.push({ id: step.id, label: step.label, status: step.status as ThinkingStepStatus, detail: step.detail })
      message.thinkingSteps = steps
      message.generationStatus = step.id === 'answer_validating' ? 'validating' : step.status === 'error' ? 'error' : 'thinking'
      message.heartbeatText = step.status === 'running' ? step.label : message.heartbeatText
    })
  }

  function cancelActive(markMessage = true) {
    requestEpoch += 1
    controller?.abort()
    controller = null
    const conversationId = requestConversationId
    requestConversationId = null
    if (!markMessage || !conversationId) return
    const session = conversationStore.sessions.find(item => item.id === conversationId)
    const loadingMessage = session?.messages.find(message => message.loading)
    if (!loadingMessage) return
    patch(conversationId, loadingMessage.id, message => {
      message.loading = false
      message.interrupted = true
      message.generationStatus = 'cancelled'
      message.heartbeatText = ''
      if (!message.content) message.content = '已停止生成。'
    })
  }

  async function sendQuestion(
    query: string,
    options: { skipUserMessage?: boolean; uploadedFiles?: ChatFileInfo[]; useWeb?: boolean } = {},
  ): Promise<AssistantAnswerCompletion | null> {
    const cleanQuery = query.trim()
    if (!cleanQuery || pending.value) return null
    cancelActive(false)
    const session = conversationStore.ensureConversation(cleanQuery)
    const conversationId = session.id
    const capturedContext = contextKey.value
    const epoch = ++requestEpoch
    requestConversationId = conversationId
    controller = new AbortController()
    const files = options.uploadedFiles ?? []

    if (!options.skipUserMessage) {
      conversationStore.appendMessage(conversationId, {
        id: makeId(), role: 'user', mode: 'chat', source: 'assistant', content: cleanQuery,
        uploadedFiles: files.length ? files : undefined, createdAt: nowStr(),
      })
    }
    const assistantMessageId = makeId()
    conversationStore.appendMessage(conversationId, {
      id: assistantMessageId, role: 'assistant', mode: 'chat', source: 'assistant', content: '', createdAt: nowStr(),
      loading: true, generationStatus: 'preparing', heartbeatText: '正在理解你的问题…', thinkingSteps: [],
    })
    conversationStore.setDraft('')

    try {
      let webEvidenceResults: WebEvidenceResult[] = []
      if (options.useWeb) {
        patch(conversationId, assistantMessageId, message => { message.heartbeatText = '正在查找相关公开资料…' })
        const response = await (services.webSearch ?? searchWebEvidence)({ query: cleanQuery, scope: 'agriculture', max_results: 5, freshness: 'any', user_confirmed: true }, controller.signal)
        if (!isCurrent(epoch, conversationId, capturedContext)) return null
        webEvidenceResults = response.results
      }

      const hasFarm = Boolean(contextStore.selection.farmId)
      const hasField = Boolean(contextStore.selection.fieldId)
      const backendQuery = hasField ? `${formatFieldContextForPrompt(contextStore.fieldContext)}\n\n用户问题：\n${cleanQuery}` : cleanQuery
      const result = await runRuleAwareConversation({
        query: backendQuery,
        answerMode: 'thinking',
        contextMode: hasFarm ? 'farm' : 'general',
        contextFocus: hasField ? 'field' : hasFarm ? 'farm_overview' : undefined,
        farmId: contextStore.selection.farmId || undefined,
        fieldId: contextStore.selection.fieldId || undefined,
        seasonId: contextStore.selection.seasonId || undefined,
        region: hasField ? contextStore.fieldContext.region : undefined,
        variety: hasField ? contextStore.fieldContext.variety_name : undefined,
        season: hasField ? contextStore.fieldContext.growth_stage : undefined,
        fileIds: files.map(file => file.file_id),
        webEvidenceResults,
        signal: controller.signal,
      }, {
        onStep: step => { if (isCurrent(epoch, conversationId, capturedContext)) applyStep(conversationId, assistantMessageId, step) },
        onDelta: text => {
          if (!isCurrent(epoch, conversationId, capturedContext)) return
          patch(conversationId, assistantMessageId, message => {
            message.content += text
            message.generationStatus = 'streaming'
            message.heartbeatText = ''
          })
        },
        onHeartbeat: payload => {
          if (!isCurrent(epoch, conversationId, capturedContext)) return
          patch(conversationId, assistantMessageId, message => { message.heartbeatText = payload.message || '仍在处理，请稍候。' })
        },
        onFinal: final => {
          if (!isCurrent(epoch, conversationId, capturedContext)) return
          patch(conversationId, assistantMessageId, message => {
            message.content = final.answerResult.answer
            message.answerResult = final.answerResult
            message.evidenceList = final.evidenceList
            message.webEvidenceResults = final.answerResult.webEvidenceResults
            message.matchedRules = final.answerResult.matched_rules
            message.generationStatus = 'validating'
          })
        },
        onStreamFallback: () => {
          if (!isCurrent(epoch, conversationId, capturedContext)) return
          patch(conversationId, assistantMessageId, message => { message.heartbeatText = '正在通过安全回答通道继续处理…' })
        },
      }, services.conversationTransport)

      if (!isCurrent(epoch, conversationId, capturedContext)) return null
      patch(conversationId, assistantMessageId, message => {
        message.loading = false
        message.content = result.answerResult.answer
        message.answerResult = result.answerResult
        message.evidenceList = result.evidenceList
        message.webEvidenceResults = result.answerResult.webEvidenceResults
        message.matchedRules = result.answerResult.matched_rules
        message.generationStatus = 'done'
        message.heartbeatText = ''
        message.thinkingSteps?.forEach(step => { if (step.status === 'running' || step.status === 'pending') step.status = 'done' })
      })
      return { conversationId, assistantMessageId, query: cleanQuery, result }
    } catch (cause) {
      if (!isCurrent(epoch, conversationId, capturedContext) || (cause instanceof Error && cause.name === 'AbortError')) return null
      patch(conversationId, assistantMessageId, message => {
        message.loading = false
        message.generationStatus = 'error'
        message.error = userError(cause)
        message.content = ''
        message.heartbeatText = ''
      })
      return null
    } finally {
      if (epoch === requestEpoch) {
        controller = null
        requestConversationId = null
      }
    }
  }

  function stopGeneration() {
    cancelActive(true)
  }

  async function regenerateAssistant(messageId: string) {
    const conversation = activeConversation.value
    if (!conversation) return null
    const assistantIndex = conversation.messages.findIndex(message => message.id === messageId && message.role === 'assistant')
    if (assistantIndex < 0) return null
    const userMessage = [...conversation.messages.slice(0, assistantIndex)].reverse().find(message => message.role === 'user')
    if (!userMessage) return null
    conversationStore.truncateConversationAfter(conversation.id, messageId, false)
    return sendQuestion(userMessage.content, { skipUserMessage: true, uploadedFiles: userMessage.uploadedFiles })
  }

  async function editAndRegenerate(messageId: string, content: string) {
    const conversation = activeConversation.value
    const message = conversation?.messages.find(item => item.id === messageId && item.role === 'user')
    if (!conversation || !message || !content.trim()) return null
    conversationStore.patchMessage(conversation.id, messageId, target => { target.content = content.trim(); target.edited = true })
    conversationStore.truncateConversationAfter(conversation.id, messageId, true)
    return sendQuestion(content, { skipUserMessage: true, uploadedFiles: message.uploadedFiles })
  }

  watch([activeConversationId, contextKey, () => authStore.authStatus], ([conversationId, nextContext, status], [, previousContext]) => {
    if (!requestConversationId) return
    if (requestConversationId !== conversationId || nextContext !== previousContext || status !== 'authenticated') cancelActive(true)
  })
  onBeforeUnmount(() => cancelActive(false))

  return { activeConversation, activeConversationId, draft, pending, sendQuestion, stopGeneration, regenerateAssistant, editAndRegenerate }
}
