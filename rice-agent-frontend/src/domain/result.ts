import type { TechnicalDetail, UserSemanticStatus } from './status'
import type { ArtifactForUser } from './artifact'
import type { EvidenceForUser } from './evidence'
import type { SpatialResultType } from './spatial'

export interface ResultForUser {
  status: UserSemanticStatus
  readable: boolean
  hasArtifacts: boolean
  numericResultAllowed: boolean
  message: string
  technicalDetail: TechnicalDetail
}

export type ResultPresentationKind = 'fertilizer' | 'cultivation' | 'phenology' | 'other'

export interface ResultMetricForUser {
  label: string
  value: string
  emphasis?: boolean
}

export interface ResultDataSourceForUser {
  label: string
  detail: string
}

export interface ResultTechnicalItem {
  label: string
  value: string
}

export interface ResultStructuredItemForUser {
  id: string
  label: string
  detail: string
  value?: string
}

export interface CultivationResultForUser {
  stages: ResultStructuredItemForUser[]
  recommendations: ResultStructuredItemForUser[]
}

export interface PhenologyResultForUser {
  currentStage: string
  timeline: ResultStructuredItemForUser[]
  boundary: string
}

export interface ResultPresentation {
  resultId: string
  taskId: string
  fieldId: string | null
  kind: ResultPresentationKind
  spatialType: SpatialResultType
  title: string
  sourceLabel: string
  status: UserSemanticStatus
  statusLabel: string
  executionStatusLabel: string
  readabilityStatusLabel: string
  fieldLabel: string
  seasonLabel: string
  summary: string
  generatedAt: string
  metrics: ResultMetricForUser[]
  dataSources: ResultDataSourceForUser[]
  evidence: EvidenceForUser[]
  artifacts: ArtifactForUser[]
  previewArtifact: ArtifactForUser | null
  machineArtifact: ArtifactForUser | null
  warnings: string[]
  cultivation: CultivationResultForUser | null
  phenology: PhenologyResultForUser | null
  technicalItems: ResultTechnicalItem[]
}
