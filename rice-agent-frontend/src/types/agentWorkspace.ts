import type { AlgorithmResultFileRecord } from './algorithms'
import type { Farm, Field, GrowingSeason } from './imagery'

export interface WorkspaceLifecycleEvent {
  event_id: string
  task_id: string
  status: 'CREATED' | 'QUEUED' | 'RUNNING' | 'SUCCEEDED' | 'FAILED' | 'CANCELLED'
  occurred_at: string
  source: string
  actor_type?: string
  reason?: string | null
}

export interface WorkspaceAsset {
  asset_id: string
  asset_name: string
  asset_kind: string
  capture_date?: string | null
  sensor_type?: string | null
  status: string
  eligibility: 'CANDIDATE' | 'NOT_ELIGIBLE' | string
  eligibility_reason: string
  has_result: boolean
}

export interface WorkspaceResult {
  result_id: string
  task_id: string
  algorithm_id?: string | null
  algorithm_key?: string | null
  status: string
  created_at?: string | null
  summary?: Record<string, unknown> | null
  warnings: string[]
  files: AlgorithmResultFileRecord[]
}

export interface WorkspaceTask {
  task_id: string
  algorithm_id: string
  algorithm_key?: string | null
  status: string
  message: string
  created_at?: string | null
  lifecycle_history_status: 'IN_PROGRESS' | 'COMPLETE' | 'LEGACY_INCOMPLETE' | 'INVALID' | string
  lifecycle_events: WorkspaceLifecycleEvent[]
}

export interface AgentWorkspaceContext {
  farms: Farm[]
  fields: Field[]
  seasons: GrowingSeason[]
  current_farm?: Farm | null
  current_field?: Field | null
  current_season?: GrowingSeason | null
  assets: WorkspaceAsset[]
  recent_results: WorkspaceResult[]
  recent_tasks: WorkspaceTask[]
}
