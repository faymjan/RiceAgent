import { get } from './client'
import type { AgentWorkspaceContext } from '@/types/agentWorkspace'

function withQuery(params: { farm_id?: string; field_id?: string; season_id?: string }) {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value) query.set(key, value)
  })
  const suffix = query.toString()
  return suffix ? `/api/agent/workspace/context?${suffix}` : '/api/agent/workspace/context'
}

export function getAgentWorkspaceContext(
  params: { farm_id?: string; field_id?: string; season_id?: string },
  signal?: AbortSignal,
): Promise<AgentWorkspaceContext> {
  return get<AgentWorkspaceContext>(withQuery(params), signal)
}
