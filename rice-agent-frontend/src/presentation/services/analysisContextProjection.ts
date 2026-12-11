import { readonly, shallowRef } from 'vue'
import type { EvidenceForUser } from '@/domain/evidence'

export type AnalysisContextTone = 'neutral' | 'primary' | 'success' | 'warning' | 'error'
export type AnalysisContextMode = 'activity' | 'output'

export interface AnalysisActivityProjection {
  label: string
  tone: AnalysisContextTone
  message: string
  progress?: number
  readableResultId?: string
}

export interface AnalysisOutputProjection {
  label: string
  tone: AnalysisContextTone
  evidence: EvidenceForUser[]
  evidenceCount: number
  artifactCount: number
  recommendedArtifactName?: string
}

export interface AnalysisSpatialProjection {
  activeLayer: string
  renderabilityLabel: string
  spatialReferenceLabel: string
  extentLabel: string
  legendEntries: string[]
  summaryMetrics?: string[]
  unit?: string | null
}

export interface AnalysisContextProjection {
  mode: AnalysisContextMode
  title: string
  scope: string[]
  inputSummary: string[]
  activity: AnalysisActivityProjection | null
  output: AnalysisOutputProjection | null
  spatial?: AnalysisSpatialProjection | null
}

const EMPTY_PROJECTION: AnalysisContextProjection = {
  mode: 'activity', title: '分析活动', scope: [], inputSummary: [], activity: null, output: null, spatial: null,
}

const projection = shallowRef<AnalysisContextProjection>(EMPTY_PROJECTION)
let currentOwner: symbol | null = null

export function publishAnalysisContext(owner: symbol, value: AnalysisContextProjection) {
  currentOwner = owner
  projection.value = value
}

export function clearAnalysisContext(owner: symbol) {
  if (currentOwner !== owner) return
  currentOwner = null
  projection.value = EMPTY_PROJECTION
}

export function useAnalysisContextProjectionReader() {
  return readonly(projection)
}
