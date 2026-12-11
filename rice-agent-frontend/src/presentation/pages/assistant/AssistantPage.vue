<template>
  <div class="assistant-page" :class="{ 'assistant-page--home': isHome }" :style="{ '--assistant-composer-safe-inset': `${composerInset}px` }">
    <section class="assistant-page__main">
      <AssistantContextBar
        :context-open="contextIsOpen"
        @open-conversations="conversationDrawerOpen = true"
        @open-context="openForViewport"
      />

      <WorkbenchHome
        v-if="isHome"
        :display-name="authStore.currentUser?.name"
        :context-summary="contextSummary"
        :context-complete="hasFieldContext"
        :assets="workspaceStore.assets"
        :tasks="workspaceStore.recentTasks"
        :results="workspaceStore.existingResults"
        @prompt="setPrompt"
        @open-context="openForViewport"
        @view-task="viewTask"
        @view-result="viewResult"
      >
        <template #composer><AssistantComposer ref="composer" variant="home" v-bind="composerProps" @update:model-value="conversationStore.setDraft" @submit="submit" @stop="conversation.stopGeneration" @upload-file="assistantFiles.upload" @remove-file="assistantFiles.remove" @create-draft="assistantFiles.createDraft" @confirm-draft="assistantFiles.confirmDraft" @toggle-speech="speech.toggle" @resize="composerInset = $event" /></template>
      </WorkbenchHome>

      <template v-else>
        <ConversationThread
          :messages="messages"
          :conversation-id="activeConversationId"
          :scope-key="conversationScopeKey"
          :composer-inset="composerInset"
          @prompt="setPrompt"
          @open-context="openForViewport"
          @stop="conversation.stopGeneration"
          @retry="retryMessage"
          @edit="editMessage"
          @evidence="openEvidence"
          @view-result="viewResult"
          @choose-tool="chooseTool"
          @fresh-execution="freshExecution"
          @explain="explainResult"
        />
        <AssistantComposer ref="composer" variant="conversation" v-bind="composerProps" @update:model-value="conversationStore.setDraft" @submit="submit" @stop="conversation.stopGeneration" @upload-file="assistantFiles.upload" @remove-file="assistantFiles.remove" @create-draft="assistantFiles.createDraft" @confirm-draft="assistantFiles.confirmDraft" @toggle-speech="speech.toggle" @resize="composerInset = $event" />
      </template>
    </section>

    <AppDrawer :open="conversationDrawerOpen" title="对话记录" side="left" initial-focus-selector=".conversation-sidebar__new" @close="conversationDrawerOpen = false">
      <ConversationSidebar class="assistant-page__drawer-sidebar" :summaries="summaries" :active-conversation-id="activeConversationId" @new="createConversation" @select="selectConversation" />
    </AppDrawer>
    <AppDrawer :open="compactOpen" title="工作支持" side="right" @close="compactOpen = false">
      <AssistantContextPanel class="assistant-page__drawer-context" />
    </AppDrawer>
    <EvidenceDrawer :open="evidenceDrawerOpen" :evidence="selectedEvidence" :web-evidence="selectedWebEvidence" @close="evidenceDrawerOpen = false" @open-knowledge="openKnowledge" />
  </div>
</template>

<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { storeToRefs } from 'pinia'
import { useRouter } from 'vue-router'
import { AppDrawer } from '@/design'
import { CHAT_FILE_ACCEPT } from '@/api/chatFiles'
import { mapEvidenceForUser } from '@/adapters/evidence'
import type { EvidenceForUser } from '@/domain/evidence'
import type { WebEvidenceResult } from '@/types/api'
import type { ChatMessage } from '@/types/chat'
import { isSafeEntityId } from '@/router/access'
import { ROUTE_NAMES } from '@/router/routeNames'
import { assistantHandoffQuery } from '@/presentation/composables/useCrossModuleHandoff'
import { useAuthStore } from '@/stores/auth'
import { useContextStore } from '@/stores/context'
import { useConversationStore } from '@/stores/conversation'
import { useWorkspaceStore } from '@/stores/workspace'
import { useAssistantConversation } from '@/presentation/composables/useAssistantConversation'
import { useAssistantExecution } from '@/presentation/composables/useAssistantExecution'
import { useAssistantFiles } from '@/presentation/composables/useAssistantFiles'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'
import { useSpeechInput } from '@/presentation/composables/useSpeechInput'
import ConversationSidebar from '@/presentation/components/assistant/ConversationSidebar.vue'
import AssistantContextBar from '@/presentation/components/assistant/AssistantContextBar.vue'
import AssistantContextPanel from '@/presentation/components/assistant/AssistantContextPanel.vue'
import WorkbenchHome from '@/presentation/components/assistant/WorkbenchHome.vue'
import ConversationThread from '@/presentation/components/assistant/ConversationThread.vue'
import AssistantComposer from '@/presentation/components/assistant/AssistantComposer.vue'
import EvidenceDrawer from '@/presentation/components/assistant/EvidenceDrawer.vue'

const router = useRouter()
const authStore = useAuthStore()
const contextStore = useContextStore()
const conversationStore = useConversationStore()
const workspaceStore = useWorkspaceStore()
const { summaries, activeConversationId, activeConversation, draft } = storeToRefs(conversationStore)
const { desktopExpanded, compactOpen, openForViewport } = useContextPanelState()
const conversation = useAssistantConversation()
const execution = useAssistantExecution()
const assistantFiles = useAssistantFiles()
const composer = ref<InstanceType<typeof AssistantComposer> | null>(null)
const composerInset = ref(132)
const speech = useSpeechInput(text => conversationStore.setDraft([conversationStore.draft, text].filter(Boolean).join(' ')))
const conversationDrawerOpen = ref(false)
const evidenceDrawerOpen = ref(false)
const selectedEvidence = ref<EvidenceForUser[]>([])
const selectedWebEvidence = ref<WebEvidenceResult[]>([])

const messages = computed(() => activeConversation.value?.messages ?? [])
const isHome = computed(() => messages.value.length === 0)
const contextIsOpen = computed(() => compactOpen.value || (typeof window !== 'undefined' && window.matchMedia('(min-width: 1600px)').matches && desktopExpanded.value))
const hasFieldContext = computed(() => Boolean(contextStore.selection.farmId && contextStore.selection.fieldId && contextStore.selection.seasonId))
const contextSummary = computed(() => contextStore.currentField
  ? [contextStore.currentField.field_name, contextStore.currentSeason?.season_name || '未选择生产季'].join(' / ')
  : '选择田块以启用专业分析')
const conversationScopeKey = computed(() => [authStore.currentUser?.id || '', authStore.currentOrg?.id || ''].join(':'))
const composerProps = computed(() => ({
  modelValue: draft.value,
  pending: conversation.pending.value,
  uploading: assistantFiles.uploading.value,
  files: assistantFiles.files.value,
  drafts: assistantFiles.drafts.value,
  confirmResults: assistantFiles.confirmResults.value,
  workingDraftId: assistantFiles.workingDraftId.value,
  error: assistantFiles.error.value,
  speechSupported: speech.supported.value,
  recording: speech.recording.value,
  transcribing: speech.transcribing.value,
  speechError: speech.error.value,
  accept: CHAT_FILE_ACCEPT,
}))

async function createConversation() {
  conversation.stopGeneration()
  conversationStore.createNewConversation()
  assistantFiles.reset()
  conversationDrawerOpen.value = false
  await nextTick()
  composer.value?.focus()
}

function selectConversation(id: string) {
  conversation.stopGeneration()
  conversationStore.selectConversation(id)
  conversationDrawerOpen.value = false
}

function setPrompt(value: string) {
  conversationStore.setDraft(value)
  void nextTick(() => composer.value?.focus())
}

async function submit(payload: { query: string; useWeb: boolean }) {
  const completion = await conversation.sendQuestion(payload.query, { uploadedFiles: [...assistantFiles.files.value], useWeb: payload.useWeb })
  if (!completion) return
  assistantFiles.reset()
  const plan = completion.result.answerResult.agentPlan
  if ((plan?.intent === 'algorithm_request' || plan?.intent === 'result_explanation') && !plan.should_ask_clarifying_question && hasFieldContext.value) {
    await execution.executeForMessage(completion.conversationId, completion.assistantMessageId, completion.query)
  }
}

async function retryMessage(messageId: string) {
  const completion = await conversation.regenerateAssistant(messageId)
  if (!completion) return
  const plan = completion.result.answerResult.agentPlan
  if ((plan?.intent === 'algorithm_request' || plan?.intent === 'result_explanation') && !plan.should_ask_clarifying_question && hasFieldContext.value) await execution.executeForMessage(completion.conversationId, completion.assistantMessageId, completion.query)
}

async function editMessage(payload: { messageId: string; content: string }) {
  const completion = await conversation.editAndRegenerate(payload.messageId, payload.content)
  if (!completion) return
  const plan = completion.result.answerResult.agentPlan
  if ((plan?.intent === 'algorithm_request' || plan?.intent === 'result_explanation') && !plan.should_ask_clarifying_question && hasFieldContext.value) await execution.executeForMessage(completion.conversationId, completion.assistantMessageId, completion.query)
}

async function chooseTool(payload: { messageId: string; toolKey: string }) {
  const toolRoutes = { cultivation: ROUTE_NAMES.expertCultivation, phenology: ROUTE_NAMES.expertPhenology, rgb_fertilization: ROUTE_NAMES.expertRgb, multispectral_fertilization: ROUTE_NAMES.expertMultispectral, satellite_fertilization: ROUTE_NAMES.expertSatellite } as const
  const routeName = toolRoutes[payload.toolKey as keyof typeof toolRoutes]
  if (!routeName) return
  void router.push({ name: routeName, query: { ...assistantHandoffQuery(activeConversationId.value), ...(contextStore.selection.farmId ? { farm: contextStore.selection.farmId } : {}), ...(contextStore.selection.fieldId ? { field: contextStore.selection.fieldId } : {}), ...(contextStore.selection.seasonId ? { season: contextStore.selection.seasonId } : {}) } })
}

async function freshExecution(messageId: string) {
  if (!activeConversationId.value) return
  const index = messages.value.findIndex(message => message.id === messageId)
  const query = index > 0 ? messages.value.slice(0, index).reverse().find(message => message.role === 'user')?.content : undefined
  if (!query) return
  await execution.executeForMessage(activeConversationId.value, messageId, query, { executionFreshness: 'FRESH_REQUIRED' })
}

function explainResult(title: string) {
  setPrompt(`请解释“${title}”中的关键结果、字段含义和下一步；不要改变算法结果，也请区分资料依据。`)
}

function openEvidence(message: ChatMessage) {
  selectedEvidence.value = (message.evidenceList ?? []).map(item => mapEvidenceForUser(item))
  selectedWebEvidence.value = message.webEvidenceResults ?? []
  evidenceDrawerOpen.value = true
}

function openKnowledge() {
  evidenceDrawerOpen.value = false
  void router.push({ name: ROUTE_NAMES.knowledge, query: { ...assistantHandoffQuery(activeConversationId.value), ...(contextStore.selection.farmId ? { farm: contextStore.selection.farmId } : {}), ...(contextStore.selection.fieldId ? { field: contextStore.selection.fieldId } : {}), ...(contextStore.selection.seasonId ? { season: contextStore.selection.seasonId } : {}) } })
}

function viewTask(taskId: string) {
  if (!isSafeEntityId(taskId) || !workspaceStore.recentTasks.some(task => task.task_id === taskId)) return
  void router.push({ name: ROUTE_NAMES.taskDetail, params: { taskId }, query: assistantHandoffQuery(activeConversationId.value) })
}

function viewResult(resultId: string) {
  if (!isSafeEntityId(resultId) || !workspaceStore.existingResults.some(result => result.result_id === resultId)) return
  void router.push({ name: ROUTE_NAMES.resultDetail, params: { resultId }, query: assistantHandoffQuery(activeConversationId.value) })
}

onMounted(async () => {
  if (!workspaceStore.loading && !workspaceStore.catalog.farms.length) await workspaceStore.refreshCatalog()
  await nextTick()
  if (window.matchMedia('(min-width: 768px)').matches) composer.value?.focus()
})
</script>

<style scoped>
.assistant-page { background: var(--v2-color-workspace-assistant); color: var(--v2-color-text-primary); display: flex; font-family: var(--app-font-family); height: 100dvh; min-height: 0; overflow: hidden; }
.assistant-page__main { display: flex; flex: 1; flex-direction: column; min-width: 0; }
.assistant-page--home .assistant-page__main { overflow-y: auto; }
.assistant-page__drawer-sidebar { border-right: 0; height: auto; margin: calc(var(--v2-space-6) * -1); min-height: 100%; width: auto; }
.assistant-page__drawer-context { margin: calc(var(--v2-space-6) * -1); min-height: 100%; }
@media (width < 768px) {
  .assistant-page { height: calc(100dvh - var(--v2-top-context-height) - var(--v2-content-safe-bottom)); }
}
</style>
