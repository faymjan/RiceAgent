import type { FieldContext } from './fieldContext'

export type AlgorithmTaskStatus =
  | 'queued'
  | 'waiting_for_algorithm'
  | 'running'
  | 'finished'
  | 'result_ingested'
  | 'error'
  | 'failed'
  | 'cancelled'
  | 'deprecated'
  | 'stub'
export type AlgorithmJsonObject = Record<string, unknown>

export interface AlgorithmTaskResponse {
  request_id?: string
  algorithm: string
  version: string
  status: AlgorithmTaskStatus
  task_id: string | null
  registry_task_id?: string | null
  result_id?: string | null
  has_result?: boolean
  pct: number
  message: string
  download_urls: string[]
  warnings: string[]
  risk_tags: string[]
  blocked_actions: string[]
  numeric_result_allowed: boolean
  input_summary: Record<string, unknown>
  raw: Record<string, unknown> | null
  real_algorithm_connected?: boolean
  summary?: string
}

export interface CultivationAlgorithmOptions {
  seed_purity: number
  germination_rate: number
  emergence_rate: number
  thousand_grain_weight: number
  allow_non_weather_defaults: boolean
}

export type CultivationPlanRequest = FieldContext & CultivationAlgorithmOptions

export type RgbFertilizerType = 'urea' | 'ammonium_sulfate' | 'custom'

export interface RgbFertilizerFormValues {
  image: File
  boundary: File | null
  fertilizer_type: RgbFertilizerType
  nitrogen_percent: number | null
  Ns: number
  DAT: number
  crop_type: string
  dose_control_mode: 'AUTO' | 'USER_RANGE'
  min_rate_kg_per_mu: number | null
  max_rate_kg_per_mu: number | null
}

export interface RgbFertilizerByAssetRequest {
  asset_id: string
  fertilizer_type: RgbFertilizerType
  nitrogen_percent: number | null
  Ns: number
  DAT: number
  crop_type: string
  boundary_asset_id: string | null
  dose_control_mode?: 'AUTO' | 'USER_RANGE'
  min_rate_kg_per_mu?: number | null
  max_rate_kg_per_mu?: number | null
}

export interface AlgorithmHealthService {
  key: 'cultivation' | 'rgb' | 'uav' | 'satellite' | string
  name: string
  base_url: string
  online: boolean
  latency_ms: number | null
  message: string
  raw?: Record<string, unknown> | null
}

export interface AlgorithmHealthResponse {
  status: string
  services: AlgorithmHealthService[]
}

export type AlgorithmRegistryStatus =
  | 'queued'
  | 'waiting_for_algorithm'
  | 'running'
  | 'finished'
  | 'success'
  | 'result_ingested'
  | 'error'
  | 'failed'
  | 'cancelled'
  | 'unknown'

export interface AlgorithmRegistryTask {
  task_id: string
  algorithm_id: string
  algorithm_key?: string | null
  native_algorithm_id?: string | null
  algorithm_version?: string | null
  downstream_task_id: string | null
  status: AlgorithmRegistryStatus
  pct: number
  message: string
  source_system: string
  source_module: string
  farm_id: string | null
  field_id: string | null
  season_id: string | null
  asset_id: string | null
  created_by: string | null
  org_id: string | null
  raw_request_json?: Record<string, unknown> | null
  raw_progress_json?: Record<string, unknown> | null
  created_at: string
  started_at: string | null
  finished_at: string | null
  error_message: string | null
  numeric_result_allowed: boolean
  execution_mode?: string
  integration_status?: string | null
  blocker_code?: string | null
  input_snapshot?: Record<string, unknown> | null
  raw_response?: Record<string, unknown> | null
  runtime_source_identity?: Record<string, unknown> | null
  current_status?: string | null
  lifecycle_history_status?: string
  lifecycle_events?: Array<{
    event_id: string
    task_id: string
    status: string
    occurred_at: string
    source: string
    actor_type?: string
    reason?: string | null
    metadata?: Record<string, unknown>
  }>
}

export interface AlgorithmRegistryTaskListItem extends AlgorithmRegistryTask {
  has_result: boolean
}

export interface AlgorithmRegistryTaskListParams {
  status?: AlgorithmRegistryStatus | ''
  algorithm_id?: string
  source_system?: string
  source_module?: string
  farm_id?: string
  field_id?: string
  season_id?: string
  asset_id?: string
  limit?: number
  offset?: number
}

export interface AlgorithmRegistryTaskListResponse {
  items: AlgorithmRegistryTaskListItem[]
  total: number
  limit: number
  offset: number
}

export interface AlgorithmResultFileRecord {
  id?: string
  file_id: string
  file_type: string
  file_name: string
  size_bytes: number | null
  file_size?: number | null
  checksum: string | null
  artifact_role?: string | null
  unit?: string | null
  rate_semantics?: string | null
  crs?: string | null
  nodata?: number | null
  dji_package_layout?: string | null
  created_at: string
  proxy_download_url: string | null
  availability: string
  status: string
}

export interface AlgorithmResultRecord {
  id: string
  task_id: string
  algorithm_id: string
  algorithm_version: string | null
  status: string
  result_summary_json: Record<string, unknown> | null
  metrics_json: Record<string, unknown> | null
  quality_json: Record<string, unknown> | null
  warnings_json: string[]
  risk_tags_json: string[]
  result_summary?: Record<string, unknown> | string | null
  metrics?: Record<string, unknown> | null
  stats?: Record<string, unknown> | null
  quality?: Record<string, unknown> | null
  warnings?: string[]
  risk_tags?: string[]
  numeric_result_allowed: boolean
  metadata_path: string | null
  raw_metadata_json: Record<string, unknown> | null
  algorithm_key?: string | null
  native_algorithm_id?: string | null
  external_task_id?: string | null
  handoff_commit?: string | null
  runtime_source_identity?: Record<string, unknown> | null
  execution_mode?: string
  integration_status?: string | null
  input_snapshot?: Record<string, unknown> | null
  raw_response?: Record<string, unknown> | null
  summary?: Record<string, unknown> | null
  confidence?: unknown
  artifacts?: Array<Record<string, unknown>>
  error?: Record<string, unknown> | null
  started_at?: string | null
  completed_at?: string | null
  created_at: string
  updated_at: string
}

export interface AlgorithmRegistryResultResponse {
  task_id: string
  algorithm_id: string | null
  status: string
  message: string
  numeric_result_allowed: boolean
  result: AlgorithmResultRecord | null
  result_files: AlgorithmResultFileRecord[]
  cached: boolean
}

export interface AlgorithmResultFileListResponse {
  task_id: string
  result_id: string
  status: string
  files: AlgorithmResultFileRecord[]
}
