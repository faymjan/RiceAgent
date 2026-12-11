import type { AnswerResult, EvidenceItem, MatchedRule } from '@/types/riceAgent'
import type { ChatFileInfo, WebEvidenceResult } from '@/types/api'
import type { AssistantExecutionPresentation, AssistantResultPresentation } from '@/domain/assistant'

export type ChatRole = 'user' | 'assistant'
export type ChatMessageMode = 'chat' | 'cultivation' | 'topdressing' | 'knowledge'

export type ThinkingStepStatus = 'pending' | 'running' | 'done' | 'warning' | 'error' | 'interrupted'
export type ChatMessageStatus = 'preparing' | 'thinking' | 'streaming' | 'validating' | 'done' | 'error' | 'cancelled'

export interface ThinkingStep {
  id: string
  label: string
  status: ThinkingStepStatus
  detail?: string
}

export interface ChatMessage {
  id: string
  role: ChatRole
  mode?: ChatMessageMode
  source?: string
  content: string
  uploadedFiles?: ChatFileInfo[]
  createdAt: string
  elapsedMs?: number
  thinkingSteps?: ThinkingStep[]
  answerResult?: AnswerResult
  evidenceList?: EvidenceItem[]
  webEvidenceResults?: WebEvidenceResult[]
  webEvidenceQuery?: string
  matchedRules?: MatchedRule[]
  error?: string
  loading?: boolean
  generationStatus?: ChatMessageStatus
  heartbeatText?: string
  edited?: boolean
  interrupted?: boolean
  assistantExecution?: AssistantExecutionPresentation
  assistantResult?: AssistantResultPresentation
}

export interface ChatSession {
  id: string
  title: string
  createdAt: string
  updatedAt: string
  messages: ChatMessage[]
  pinned?: boolean
  archived?: boolean
}

export interface ChatProjectFolder {
  id: string
  name: string
  createdAt: string
  updatedAt: string
}

export type ChatProjectFolderSelection = 'all' | 'unfiled' | string
export type ChatProjectFolderAssignments = Record<string, string>

// ── Helpers ───────────────────────────────────────────────────────────────────

export function formatElapsed(ms: number): string {
  const totalSeconds = Math.max(0, Math.round(ms / 1000))
  if (totalSeconds < 60) return `${totalSeconds} 秒`
  const seconds = totalSeconds % 60
  const totalMinutes = Math.floor(totalSeconds / 60)
  if (totalMinutes < 60) return `${totalMinutes}m ${String(seconds).padStart(2, '0')}s`
  const minutes = totalMinutes % 60
  const hours = Math.floor(totalMinutes / 60)
  return `${hours}h ${String(minutes).padStart(2, '0')}m ${String(seconds).padStart(2, '0')}s`
}

export function makeId(): string {
  return Math.random().toString(36).slice(2, 10)
}

export function nowStr(): string {
  return new Date().toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit', second: '2-digit' })
}

export function nowIso(): string {
  return new Date().toISOString()
}

/** Returns the canonical 5-step thinking sequence in 'pending' state. */
export function makeThinkingSteps(): ThinkingStep[] {
  return [
    { id: 'received', label: '已收到问题', status: 'pending' },
    { id: 'intent_detected', label: '正在识别问题类型', status: 'pending' },
    { id: 'scope_checked', label: '正在检查数据权限', status: 'pending' },
    { id: 'context_pack_loaded', label: '正在加载安全上下文', status: 'pending' },
    { id: 'retrieval_started', label: '正在检索知识库', status: 'pending' },
    { id: 'retrieval_degraded', label: '知识检索较慢，准备降级', status: 'pending' },
    { id: 'rules_checked', label: '正在应用风险边界', status: 'pending' },
    { id: 'algorithm_context_checked', label: '正在检查算法结果', status: 'pending' },
    { id: 'llm_started', label: '正在生成回答', status: 'pending' },
    { id: 'answer_generating', label: '正在生成回答', status: 'pending' },
    { id: 'answer_validating', label: '正在进行安全校验', status: 'pending' },
    { id: 'completed', label: '回答完成', status: 'pending' },
  ]
}

/** Truncate user's first message to a session title (max 22 chars). */
export function makeSessionTitle(text: string): string {
  const trimmed = text.trim().replace(/\s+/g, ' ')
  return trimmed.length > 22 ? trimmed.slice(0, 22) + '…' : trimmed
}

export function createEmptySession(): ChatSession {
  const now = nowIso()
  return {
    id: makeId(),
    title: '新对话',
    createdAt: now,
    updatedAt: now,
    messages: [],
  }
}

const STORAGE_KEY = 'rice_agent_chat_sessions_v1'
const CURRENT_KEY = 'rice_agent_current_session_id'
const PROJECT_FOLDERS_KEY = 'rice_chat_project_folders'
const PROJECT_FOLDER_ASSIGNMENTS_KEY = 'rice_chat_project_folder_assignments'
const MAX_SESSIONS = 30

export const LEGACY_UNSCOPED_CONVERSATION_STORAGE_KEYS = [
  STORAGE_KEY,
  CURRENT_KEY,
  PROJECT_FOLDERS_KEY,
  PROJECT_FOLDER_ASSIGNMENTS_KEY,
] as const

export interface ConversationStorageLike {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
  removeItem(key: string): void
}

export interface ConversationStorageScope {
  userId: string
  orgId: string
}

export interface ScopedConversationState {
  sessions: ChatSession[]
  activeConversationId: string | null
  projectFolders: ChatProjectFolder[]
  projectFolderAssignments: ChatProjectFolderAssignments
}

export function saveSessionsToStorage(sessions: ChatSession[]): void {
  try {
    // Keep only the most recent MAX_SESSIONS
    const toSave = sessions.slice(0, MAX_SESSIONS)
    localStorage.setItem(STORAGE_KEY, JSON.stringify(toSave))
  } catch {
    // Storage quota exceeded — silently ignore
  }
}

export function loadSessionsFromStorage(): ChatSession[] {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return []
    return JSON.parse(raw) as ChatSession[]
  } catch {
    return []
  }
}

export function saveCurrentSessionId(id: string | null): void {
  if (id === null) {
    localStorage.removeItem(CURRENT_KEY)
  } else {
    localStorage.setItem(CURRENT_KEY, id)
  }
}

export function loadCurrentSessionId(): string | null {
  return localStorage.getItem(CURRENT_KEY)
}

function normalizeProjectFolders(value: unknown): ChatProjectFolder[] {
  if (!Array.isArray(value)) return []
  return value
    .map((item) => {
      if (!item || typeof item !== 'object') return null
      const record = item as Partial<ChatProjectFolder>
      const id = typeof record.id === 'string' ? record.id.trim() : ''
      const name = typeof record.name === 'string' ? record.name.trim() : ''
      const createdAt = typeof record.createdAt === 'string' ? record.createdAt : nowIso()
      const updatedAt = typeof record.updatedAt === 'string' ? record.updatedAt : createdAt
      if (!id || !name) return null
      return { id, name, createdAt, updatedAt }
    })
    .filter((item): item is ChatProjectFolder => item !== null)
}

export function saveProjectFoldersToStorage(folders: ChatProjectFolder[]): void {
  try {
    localStorage.setItem(PROJECT_FOLDERS_KEY, JSON.stringify(normalizeProjectFolders(folders)))
  } catch {
    // Personal folder state is a convenience layer; storage failures should not block chat.
  }
}

export function loadProjectFoldersFromStorage(): ChatProjectFolder[] {
  try {
    const raw = localStorage.getItem(PROJECT_FOLDERS_KEY)
    if (!raw) return []
    return normalizeProjectFolders(JSON.parse(raw))
  } catch {
    return []
  }
}

function normalizeProjectFolderAssignments(value: unknown): ChatProjectFolderAssignments {
  if (!value || typeof value !== 'object' || Array.isArray(value)) return {}
  return Object.fromEntries(
    Object.entries(value as Record<string, unknown>)
      .map(([sessionId, folderId]) => [
        sessionId.trim(),
        typeof folderId === 'string' ? folderId.trim() : '',
      ])
      .filter(([sessionId, folderId]) => sessionId && folderId),
  )
}

export function saveProjectFolderAssignmentsToStorage(assignments: ChatProjectFolderAssignments): void {
  try {
    localStorage.setItem(PROJECT_FOLDER_ASSIGNMENTS_KEY, JSON.stringify(normalizeProjectFolderAssignments(assignments)))
  } catch {
    // Personal folder state is a convenience layer; storage failures should not block chat.
  }
}

export function loadProjectFolderAssignmentsFromStorage(): ChatProjectFolderAssignments {
  try {
    const raw = localStorage.getItem(PROJECT_FOLDER_ASSIGNMENTS_KEY)
    if (!raw) return {}
    return normalizeProjectFolderAssignments(JSON.parse(raw))
  } catch {
    return {}
  }
}

function scopedPart(value: string): string {
  return encodeURIComponent(value.trim())
}

export function conversationStorageKeys(scope: ConversationStorageScope) {
  const suffix = `${scopedPart(scope.userId)}:${scopedPart(scope.orgId)}`
  return {
    sessions: `rice_agent_chat_sessions_v2:${suffix}`,
    active: `rice_agent_current_session_id_v2:${suffix}`,
    folders: `rice_chat_project_folders_v2:${suffix}`,
    assignments: `rice_chat_project_folder_assignments_v2:${suffix}`,
  }
}

function normalizeSessions(value: unknown): ChatSession[] {
  if (!Array.isArray(value)) return []
  return value
    .filter((item): item is ChatSession => Boolean(
      item && typeof item === 'object'
      && typeof (item as ChatSession).id === 'string'
      && typeof (item as ChatSession).title === 'string'
      && typeof (item as ChatSession).createdAt === 'string'
      && typeof (item as ChatSession).updatedAt === 'string'
      && Array.isArray((item as ChatSession).messages),
    ))
    .slice(0, MAX_SESSIONS)
}

function parseStoredValue(storage: ConversationStorageLike, key: string): unknown {
  const raw = storage.getItem(key)
  if (!raw) return null
  try {
    return JSON.parse(raw)
  } catch {
    return null
  }
}

export function loadScopedConversationState(
  storage: ConversationStorageLike,
  scope: ConversationStorageScope,
): ScopedConversationState {
  const keys = conversationStorageKeys(scope)
  const sessions = normalizeSessions(parseStoredValue(storage, keys.sessions))
  const storedActive = storage.getItem(keys.active)
  const activeConversationId = storedActive && sessions.some((session) => session.id === storedActive) ? storedActive : null
  const projectFolders = normalizeProjectFolders(parseStoredValue(storage, keys.folders))
  const folderIds = new Set(projectFolders.map((folder) => folder.id))
  const projectFolderAssignments = Object.fromEntries(
    Object.entries(normalizeProjectFolderAssignments(parseStoredValue(storage, keys.assignments)))
      .filter(([sessionId, folderId]) => sessions.some((session) => session.id === sessionId) && folderIds.has(folderId)),
  )
  return { sessions, activeConversationId, projectFolders, projectFolderAssignments }
}

export function persistScopedConversationState(
  storage: ConversationStorageLike,
  scope: ConversationStorageScope,
  state: ScopedConversationState,
): void {
  const keys = conversationStorageKeys(scope)
  const sessions = normalizeSessions(state.sessions)
  storage.setItem(keys.sessions, JSON.stringify(sessions))
  if (state.activeConversationId && sessions.some((session) => session.id === state.activeConversationId)) {
    storage.setItem(keys.active, state.activeConversationId)
  } else {
    storage.removeItem(keys.active)
  }
  storage.setItem(keys.folders, JSON.stringify(normalizeProjectFolders(state.projectFolders)))
  storage.setItem(keys.assignments, JSON.stringify(normalizeProjectFolderAssignments(state.projectFolderAssignments)))
}

export function hasLegacyUnscopedConversationStorage(storage: ConversationStorageLike): boolean {
  return LEGACY_UNSCOPED_CONVERSATION_STORAGE_KEYS.some((key) => storage.getItem(key) !== null)
}

/** Format a session's updatedAt ISO string into a short human label. */
export function formatSessionDate(iso: string): string {
  const d = new Date(iso)
  const now = new Date()
  const todayStart = new Date(now.getFullYear(), now.getMonth(), now.getDate())
  const yesterdayStart = new Date(todayStart.getTime() - 86400000)

  if (d >= todayStart) {
    return d.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
  }
  if (d >= yesterdayStart) return '昨天'
  return `${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}
