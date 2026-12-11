import type { UserOrganizationScope } from './auth'

export interface ConversationSummary {
  id: string
  title: string
  createdAt: string
  updatedAt: string
  pinned: boolean
  archived: boolean
  messageCount: number
}

export interface ConversationRouteRequest {
  conversationId: string | null
  sequence: number
}

export function sameConversationScope(a: UserOrganizationScope | null, b: UserOrganizationScope | null): boolean {
  return Boolean(a && b && a.userId === b.userId && a.orgId === b.orgId)
}
