import type { TechnicalDetail, UserSemanticStatus } from './status'

export interface AssistantExecutionStage {
  id: string
  label: string
  status: UserSemanticStatus
  detail?: string
}

export interface AssistantTechnicalItem {
  label: string
  value: string
}

export interface AssistantExecutionPresentation {
  status: UserSemanticStatus
  statusLabel?: string
  title: string
  message: string
  stages: AssistantExecutionStage[]
  requestedRangeKgPerMu: { min: number; max: number } | null
  canRetry: boolean
  technicalItems: AssistantTechnicalItem[]
  technicalDetail: TechnicalDetail
  toolSelection?: AssistantToolSelectionPresentation | null
  dataReadiness?: Array<{ label: string; value: string }>
  actionPlan?: AgentActionPlanPresentation | null
}

export type AssistantRequestMode = 'CONSULT' | 'EXPLAIN_EXISTING_RESULT' | 'ANALYZE' | 'EXECUTE' | 'COMPARE' | 'MULTI_STEP'

export interface AgentActionPlanStep { id: string; label: string; status: 'complete' | 'current' | 'next' }
export interface AgentActionPlanPresentation { visible: boolean; mode: AssistantRequestMode; title: string; steps: AgentActionPlanStep[] }
export interface AssistantToolChoicePresentation { toolKey: string; label: string; dataLabel: string; available: boolean }
export interface AssistantToolSelectionPresentation { title: string; message: string; explicitChoice: boolean; ambiguousCandidates: boolean; choices?: AssistantToolChoicePresentation[] }

export interface AssistantResultMetric {
  label: string
  value: string
  emphasis?: boolean
}

export interface AssistantResultArtifact {
  id: string
  name: string
  downloadable: boolean
  downloadUrl: string | null
}

export interface AssistantResultPresentation {
  resultId: string
  taskId: string
  title: string
  summary: string
  readable: boolean
  metrics: AssistantResultMetric[]
  artifacts: AssistantResultArtifact[]
  technicalItems: AssistantTechnicalItem[]
}

export interface AssistantSafetyPresentation {
  needsNotice: boolean
  title: string
  message: string
  nextAction: string
  technicalItems: AssistantTechnicalItem[]
}
