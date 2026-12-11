import { post } from './client'
import type { SubmissionEnvelope as AlgorithmSubmissionEnvelope } from './agentRouting'

export interface SubmissionQualification {
  phenology?: {
    production_ready: string
    controlled_ready: boolean
    mode: string | null
    dates: Record<string, string | null> | null
    weather: {dataset_id: string; version: string; source_ref: string; coverage_start: string; coverage_end: string; day_count: number; unit: string; timezone: string} | null
    parameter_set: {parameter_set_id: string; version: string; source_ref: string; parameter_status: string; applicability: {scope: string}; ordered_parameters: Array<{index: number; name: string; meaning: string; value: number}>} | null
  }
  ready: boolean
  reason_codes: string[]
  input_fingerprint: string | null
  assets: Array<Record<string, unknown>>
  scope: Record<string, unknown>
  source_versions: Record<string, unknown>
}
export interface SubmissionOutcome {
  request_id: string
  status: string
  submitted: boolean
  reason_codes: string[]
  task_id: string | null
  result_id: string | null
  external_task_id: string | null
  lifecycle: { available_actions: string[] }
}
export const qualifySubmission = (body: AlgorithmSubmissionEnvelope, signal?: AbortSignal) => post<AlgorithmSubmissionEnvelope, SubmissionQualification>('/api/agent/algorithm-tools/submission-qualification', body, signal)
export const submitAlgorithm = (body: AlgorithmSubmissionEnvelope, signal?: AbortSignal) => post<AlgorithmSubmissionEnvelope, SubmissionOutcome>('/api/agent/algorithm-tools/submissions', body, signal)

export function submissionReason(code: string) {
  if (code.startsWith('INPUT_MISSING:')) return '请补齐业务参数并核对来源'
  return ({
    SATELLITE_BAND_MAPPING_REQUIRED: '请确认红光、红边、近红外的三个独立波段序号',
    SATELLITE_ASSET_PREVIEW_REQUIRED: '请先读取当前影像的波段与预览',
    SATELLITE_AOI_NO_INTERSECTION: 'AOI 与所选影像范围没有交集',
    SATELLITE_RUNTIME_SOURCE_IDENTITY_REQUIRED: '算法运行来源尚未通过核验，暂不能执行',
    AOI_GEOMETRY_REQUIRED: '请先绘制或输入真实 AOI 边界',
    SATELLITE_CLOUD_LIMIT_INVALID: '场景云量上限应为 0 到 100%',
    BAND_MAPPING_AUTHORITY_REQUIRED: '缺少可追溯的波段映射确认人和版本，请先完成来源治理',
    PLANTING_SYSTEM_MAPPING_UNRESOLVED: '栽培制度与算法参数的受控映射尚未确认，暂不能执行',
    BLOCKED_CREDENTIAL_REQUIRED: '尚未配置授权天气凭据，暂不能执行',
    WEATHER_AUTHORITY_REQUIRED: '请逐田确认天气来源、坐标与授权日期范围',
    WEATHER_RUNTIME_CONFIGURATION_REQUIRED: '天气运行配置与确认合同不一致，请重新核验',
    BLOCKED_WEATHER_COVERAGE: '授权天气日期范围不足，暂不能执行',
    SPATIAL_QUALIFICATION_REQUIRED: '影像空间范围或坐标系尚未通过核验',
    RGB_ORTHOMOSAIC_PROVENANCE_REQUIRED: '需要已确认来源的单 RGB 正射影像',
    ASSET_CONTENT_CHANGED: '影像文件已变化，请重新登记资产',
    ASSET_FILE_UNAVAILABLE: '已登记影像文件当前不可读取',
    AUTHORITATIVE_ASSET_GROUP_REQUIRED: '分波段资产组尚未接入本系统工作流',
    BUSINESS_PARAMETERS_INVALID: '请检查参数范围与处方选项',
    SATELLITE_SOURCE_IDENTITY_UNSTABLE: '卫星算法来源版本尚未稳定，正式派发暂未开放',
    WEATHER_AND_VARIETY_AUTHORITY_REQUIRED: '需要授权天气数据和生育期模型参数集来源',
    PHENOLOGY_ISOLATED_RUNTIME_SESSION_REQUIRED: '当前生产范围未授权受控验证',
    PHENOLOGY_GOVERNED_SCOPE_REQUIRED: '请先选择农场、田块和生产季',
    PHENOLOGY_APPLICABILITY_MISMATCH: '模型参数集不适用于当前模式或日期',
    PHENOLOGY_AUTHORITY_INACTIVE: '模型参数集授权已失效，请重新核验',
    WEATHER_AUTHORITY_CHANGED: '天气来源或生产范围已变化，请重新核验',
    DIRECT_TRANSPLANT_DATE_FORBIDDEN: '直播生产季不应登记移栽日期',
    TRANSPLANT_DATE_REQUIRED: '机插生产季需要有效的移栽日期',
    SOWING_DATE_REQUIRED: '生产季尚未登记播种日期',
    BLOCKED_PARAMETER_PROVENANCE: '既有参数仅限受控测试；真实品种来源、校准与生产适用性尚未确认',
    INPUT_CHANGED_RECONFIRM: '输入已改变，请重新核验',
    RECONCILIATION_REQUIRED: '提交结果尚未确认，请核对原请求，勿重复创建',
    REGISTERED_BOUNDARY_AUTHORITY_REQUIRED: '资产附带边界尚缺受控来源，请核对资产登记',
  } as Record<string,string>)[code] || '有一项提交条件尚未满足，请核对输入与来源'
}

export const requestSubmissionCancellation = (taskId: string) => post<Record<string, never>, {status: string; raw_response?: {cancel_requested?: boolean}; error?: unknown}>(`/api/algorithms/tasks/${encodeURIComponent(taskId)}/cancel`, {})
