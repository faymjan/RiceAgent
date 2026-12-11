import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import type { UserOrganizationScope } from '@/domain/auth'
import type { ConversationRouteRequest } from '@/domain/conversation'
import { sameConversationScope } from '@/domain/conversation'
import { beginNewConversation } from '@/utils/newConversation'
import {
  createEmptySession,
  hasLegacyUnscopedConversationStorage,
  loadScopedConversationState,
  makeSessionTitle,
  nowIso,
  persistScopedConversationState,
  type ChatProjectFolder,
  type ChatProjectFolderAssignments,
  type ChatProjectFolderSelection,
  type ChatMessage,
  type ChatSession,
  type ConversationStorageLike,
} from '@/types/chat'

function browserStorage(): ConversationStorageLike | null {
  return typeof window === 'undefined' ? null : window.localStorage
}

function draftStorageKey(scope: UserOrganizationScope) {
  return `rice_agent_conversation_drafts_v1:${encodeURIComponent(scope.userId)}:${encodeURIComponent(scope.orgId)}`
}

function normalizeDrafts(value: unknown): Record<string, string> {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return {}
  return Object.fromEntries(Object.entries(value as Record<string, unknown>)
    .filter(([id, draft]) => Boolean(id) && typeof draft === 'string' && draft.trim())
    .map(([id, draft]) => [id, String(draft).slice(0, 20_000)]))
}

export const useConversationStore = defineStore('conversation', () => {
  const ownerScope = ref<UserOrganizationScope | null>(null)
  const sessions = ref<ChatSession[]>([])
  const activeConversationId = ref<string | null>(null)
  const conversationDrafts = ref<Record<string, string>>({})
  const homeDraft = ref('')
  const projectFolders = ref<ChatProjectFolder[]>([])
  const projectFolderAssignments = ref<ChatProjectFolderAssignments>({})
  const selectedProjectFolderId = ref<ChatProjectFolderSelection>('all')
  const legacyUnscopedStoragePresent = ref(false)
  const routeRequest = ref<ConversationRouteRequest>({ conversationId: null, sequence: 0 })
  let storage: ConversationStorageLike | null = null
  let hydrating = false

  const activeConversation = computed(() => sessions.value.find((item) => item.id === activeConversationId.value))
  const messages = computed(() => activeConversation.value?.messages ?? [])
  const draft = computed(() => activeConversationId.value ? conversationDrafts.value[activeConversationId.value] ?? '' : homeDraft.value)
  const summaries = computed(() => sessions.value.map((item) => ({
    id: item.id,
    title: item.title,
    createdAt: item.createdAt,
    updatedAt: item.updatedAt,
    pinned: Boolean(item.pinned),
    archived: Boolean(item.archived),
    messageCount: item.messages.length,
  })))

  function resetMemory() {
    sessions.value = []
    activeConversationId.value = null
    conversationDrafts.value = {}
    homeDraft.value = ''
    projectFolders.value = []
    projectFolderAssignments.value = {}
    selectedProjectFolderId.value = 'all'
  }

  function setScope(next: UserOrganizationScope, storageOverride?: ConversationStorageLike) {
    if (sameConversationScope(ownerScope.value, next)) return
    hydrating = true
    resetMemory()
    ownerScope.value = { ...next }
    storage = storageOverride ?? browserStorage()
    legacyUnscopedStoragePresent.value = storage ? hasLegacyUnscopedConversationStorage(storage) : false
    if (storage) {
      const state = loadScopedConversationState(storage, next)
      sessions.value = state.sessions
      activeConversationId.value = state.activeConversationId
      projectFolders.value = state.projectFolders
      projectFolderAssignments.value = state.projectFolderAssignments
      try { conversationDrafts.value = normalizeDrafts(JSON.parse(storage.getItem(draftStorageKey(next)) || '{}')) } catch { conversationDrafts.value = {} }
    }
    hydrating = false
  }

  function persist() {
    if (hydrating || !storage || !ownerScope.value) return
    try {
      persistScopedConversationState(storage, ownerScope.value, {
        sessions: sessions.value,
        activeConversationId: activeConversationId.value,
        projectFolders: projectFolders.value,
        projectFolderAssignments: projectFolderAssignments.value,
      })
      storage.setItem(draftStorageKey(ownerScope.value), JSON.stringify(conversationDrafts.value))
    } catch {
      // Quota or browser privacy errors must not break the active conversation.
    }
  }

  function requestConversationRoute(conversationId: string | null) {
    routeRequest.value = { conversationId, sequence: routeRequest.value.sequence + 1 }
  }

  function createNewConversation(factory: () => ChatSession = createEmptySession): string {
    const transition = beginNewConversation(sessions.value, activeConversationId.value, factory)
    if (transition.created) sessions.value = transition.sessions
    activeConversationId.value = transition.currentSessionId
    conversationDrafts.value[transition.currentSessionId] = ''
    selectedProjectFolderId.value = 'all'
    requestConversationRoute(transition.currentSessionId)
    return transition.currentSessionId
  }

  function ensureConversation(firstUserMessage: string): ChatSession {
    const current = activeConversation.value
    if (current) return current
    const now = nowIso()
    const session: ChatSession = {
      id: createEmptySession().id,
      title: makeSessionTitle(firstUserMessage),
      createdAt: now,
      updatedAt: now,
      messages: [],
    }
    sessions.value.unshift(session)
    activeConversationId.value = session.id
    if (homeDraft.value) {
      conversationDrafts.value[session.id] = homeDraft.value
      homeDraft.value = ''
    }
    requestConversationRoute(session.id)
    return session
  }

  function selectConversation(id: string, requestRoute = true): boolean {
    if (!sessions.value.some((item) => item.id === id)) return false
    activeConversationId.value = id
    if (requestRoute) requestConversationRoute(id)
    return true
  }

  function selectConversationFromRoute(id: string): boolean {
    return selectConversation(id, false)
  }

  function clearActiveSelection() {
    activeConversationId.value = null
  }

  function appendMessage(conversationId: string, message: ChatMessage): boolean {
    const conversation = sessions.value.find((item) => item.id === conversationId)
    if (!conversation) return false
    conversation.messages.push(message)
    conversation.updatedAt = nowIso()
    return true
  }

  function patchMessage(conversationId: string, messageId: string, patcher: (message: ChatMessage) => void): boolean {
    const conversation = sessions.value.find((item) => item.id === conversationId)
    const message = conversation?.messages.find((item) => item.id === messageId)
    if (!conversation || !message) return false
    patcher(message)
    conversation.updatedAt = nowIso()
    return true
  }

  function truncateConversationAfter(conversationId: string, messageId: string, keepTarget: boolean): boolean {
    const conversation = sessions.value.find((item) => item.id === conversationId)
    if (!conversation) return false
    const index = conversation.messages.findIndex((item) => item.id === messageId)
    if (index < 0) return false
    conversation.messages.splice(index + (keepTarget ? 1 : 0))
    conversation.updatedAt = nowIso()
    return true
  }

  function setDraft(value: string) {
    if (activeConversationId.value) conversationDrafts.value[activeConversationId.value] = value.slice(0, 20_000)
    else homeDraft.value = value.slice(0, 20_000)
  }

  function updateTitle(id: string, title: string): boolean {
    const conversation = sessions.value.find((item) => item.id === id)
    if (!conversation) return false
    conversation.title = title.trim().slice(0, 80) || conversation.title
    conversation.updatedAt = nowIso()
    return true
  }

  function clearScope() {
    hydrating = true
    resetMemory()
    ownerScope.value = null
    storage = null
    hydrating = false
  }

  watch([sessions, activeConversationId, projectFolders, projectFolderAssignments, conversationDrafts], persist, { deep: true, flush: 'sync' })

  return {
    ownerScope, sessions, activeConversationId, activeConversation, messages, summaries, draft, conversationDrafts,
    projectFolders, projectFolderAssignments, selectedProjectFolderId,
    legacyUnscopedStoragePresent, routeRequest,
    setScope, createNewConversation, ensureConversation, selectConversation, selectConversationFromRoute, clearActiveSelection,
    updateTitle, appendMessage, patchMessage, truncateConversationAfter, setDraft, requestConversationRoute, clearScope,
  }
})
