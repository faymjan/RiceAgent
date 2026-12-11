import type { AgentPlan } from '@/types/api'
import type { AgentActionPlanPresentation, AssistantExecutionPresentation, AssistantRequestMode } from '@/domain/assistant'

export function mapAssistantRequestMode(plan?: AgentPlan | null): AssistantRequestMode {
  if (!plan) return 'CONSULT'
  if (plan.intent === 'result_explanation') return 'EXPLAIN_EXISTING_RESULT'
  if (plan.intent === 'algorithm_request') return 'EXECUTE'
  if (plan.intent === 'file_analysis') return 'ANALYZE'
  return 'CONSULT'
}

export function mapAgentActionPlan(plan?: AgentPlan | null, execution?: AssistantExecutionPresentation | null): AgentActionPlanPresentation {
  const mode = mapAssistantRequestMode(plan)
  if (execution?.actionPlan?.visible) return execution.actionPlan
  const contract = plan?.action_plan
  if (!contract?.plan_required) return { visible: false, mode, title: '', steps: [] }
  const steps = contract.steps.map(step => ({
    id: step.step_key,
    label: step.user_label,
    status: step.status === 'complete' ? 'complete' as const : step.status === 'working' || step.status === 'blocked' ? 'current' as const : 'next' as const,
  }))
  return { visible: true, mode: 'MULTI_STEP', title: '我会这样处理', steps }
}
