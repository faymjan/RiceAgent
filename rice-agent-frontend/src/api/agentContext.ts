import { get } from '@/api/client'
import type { AgentContextPack, AgentContextPackParams } from '@/types/agentContext'

function withContextPackQuery(path: string, params: AgentContextPackParams = {}) {
  const query = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value === undefined || value === null || value === '') return
    query.set(key, String(value))
  })
  const suffix = query.toString()
  return suffix ? `${path}?${suffix}` : path
}

export function getAgentContextPack(
  params: AgentContextPackParams = {},
  signal?: AbortSignal,
): Promise<AgentContextPack> {
  return get<AgentContextPack>(withContextPackQuery('/api/agent/context-pack', params), signal)
}
