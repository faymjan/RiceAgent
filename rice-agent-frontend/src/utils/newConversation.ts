import type { ChatSession } from '@/types/chat'

export interface NewConversationTransition {
  sessions: ChatSession[]
  currentSessionId: string
  created: boolean
}

/** A blank local session is the product's real, frontend-only new-conversation draft. */
export function isBlankNewConversation(session: ChatSession | undefined): boolean {
  return Boolean(
    session
    && !session.archived
    && session.title === '新对话'
    && session.messages.length === 0,
  )
}

/** Enter a blank conversation without creating duplicate drafts on rapid clicks. */
export function beginNewConversation(
  sessions: ChatSession[],
  currentSessionId: string | null,
  createSession: () => ChatSession,
): NewConversationTransition {
  const current = sessions.find((session) => session.id === currentSessionId)
  if (current && isBlankNewConversation(current)) {
    return { sessions, currentSessionId: current.id, created: false }
  }

  const next = createSession()
  return {
    sessions: [next, ...sessions],
    currentSessionId: next.id,
    created: true,
  }
}

export function pendingConversationMessageIds(session: ChatSession | undefined): string[] {
  return session?.messages.filter((message) => message.loading).map((message) => message.id) ?? []
}
