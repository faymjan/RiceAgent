import type { AgentWorkspaceContext } from '@/types/agentWorkspace'
import type { AlgorithmRegistryTask } from '@/types/algorithms'

export function resultContextLabels(task: AlgorithmRegistryTask, context: AgentWorkspaceContext | null) {
  return {
    field: context?.fields.find(item => item.field_id === task.field_id)?.field_name,
    season: context?.seasons.find(item => item.season_id === task.season_id)?.season_name || undefined,
    asset: context?.assets.find(item => item.asset_id === task.asset_id)?.asset_name,
  }
}
