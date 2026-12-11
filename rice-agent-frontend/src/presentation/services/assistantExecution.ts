import { routeWorkspaceAgentTask, type AgentToolKey, type AgentRouteResponse } from '@/api/agentRouting'

export type AssistantExecutionOutcome =
  | { kind: 'asset_selection_required'; message: string }
  | { kind: 'routed'; response: AgentRouteResponse }

export interface AssistantExecutionTransport {
  route: typeof routeWorkspaceAgentTask
}

const defaultTransport: AssistantExecutionTransport = { route: routeWorkspaceAgentTask }

export async function executeAssistantIntent(
  input: { query: string; farmId: string; fieldId: string; seasonId: string; assetIds: string[]; requestedTool?: AgentToolKey; executionFreshness?: 'REUSE_ALLOWED' | 'FRESH_REQUIRED' },
  transport: AssistantExecutionTransport = defaultTransport,
): Promise<AssistantExecutionOutcome> {
  if (input.assetIds.length > 4) {
    return { kind: 'asset_selection_required', message: '当前上下文有多个候选资产，暂不能可靠选择；请在资产管理中明确选择后再执行。' }
  }
  const response = await transport.route({
    user_query: input.query,
    farm_id: input.farmId,
    field_id: input.fieldId,
    season_id: input.seasonId,
    asset_ids: [...input.assetIds],
    requested_tool: input.requestedTool,
    execution_freshness: input.executionFreshness,
  })
  return { kind: 'routed', response }
}
