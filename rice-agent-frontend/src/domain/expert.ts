import type { UserSemanticStatus } from './status'

export type ExpertToolKey = 'cultivation' | 'phenology' | 'rgb' | 'multispectral' | 'satellite'
export type ExpertToolArchetype = 'planning' | 'prediction' | 'spatial_prescription'
export type ExpertAssetModality = 'rgb' | 'multispectral'
export type DoseControlMode = 'AUTO' | 'USER_RANGE'

export interface ExpertRegistryMetadata {
  algorithm_key: string
  provider?: string
  integration_status?: string
  status?: string
  enabled_for_real_tasks?: boolean
  blocker_code?: string | null
}

export interface ExpertToolAvailability {
  status: UserSemanticStatus
  available: boolean
  message: string
  technical: {
    provider?: string
    integrationStatus?: string
    healthMessage?: string
    latencyMs?: number | null
    toolKey: string
    capability: string
  }
}

export interface ExpertAssetPresentation {
  id: string
  name: string
  sensorLabel: string
  status: UserSemanticStatus
  eligible: boolean
  message: string
  technical: { rawEligibility?: string; rawReason?: string; sensorType?: string | null }
}

export interface ExpertEligibilityPresentation {
  status: UserSemanticStatus
  canSubmit: boolean
  message: string
  hasExistingTask: boolean
  hasExistingResult: boolean
  technical: { rawStatus?: string; rawReason?: string; recommendedToolKey?: string | null }
}
