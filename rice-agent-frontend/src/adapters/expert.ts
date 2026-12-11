import { mapAssetStatus } from './asset'
import type { AgentToolKey } from '@/api/agentRouting'
import { mapProviderHealth } from './providerHealth'
import type { ExpertAssetModality, ExpertAssetPresentation, ExpertEligibilityPresentation, ExpertRegistryMetadata, ExpertToolAvailability, DoseControlMode } from '@/domain/expert'
import type { ExpertToolConfig } from '@/presentation/config/expertToolConfigs'
import type { WorkspaceAsset } from '@/types/agentWorkspace'
import type { AgentAlgorithmCreateTaskRequest, AgentAlgorithmDataAvailability, AgentAlgorithmRecommendRequest, AgentAlgorithmScope, AgentAlgorithmToolRecommendation } from '@/types/agentAlgorithmTools'
import type { AlgorithmHealthService } from '@/types/algorithms'

export interface ExpertCreateTaskPayload extends AgentAlgorithmCreateTaskRequest {
  dose_control_mode: DoseControlMode
  min_rate_kg_per_mu: number | null
  max_rate_kg_per_mu: number | null
}

export function mapExpertAvailability(config: ExpertToolConfig, metadata?: ExpertRegistryMetadata | null, service?: AlgorithmHealthService | null): ExpertToolAvailability {
  const health = mapProviderHealth(service ?? { online: false, message: 'NOT_REPORTED' })
  const registryEnabled = metadata?.enabled_for_real_tasks !== false && metadata?.status !== 'registered_blocked'
  const available = health.available && registryEnabled && Boolean(metadata)
  return {
    status: available ? 'ready' : health.status === 'needs_attention' ? 'unavailable' : health.status,
    available,
    message: available ? '服务正常' : '暂不可用',
    technical: {
      provider: metadata?.provider,
      integrationStatus: metadata?.integration_status,
      healthMessage: service?.message,
      latencyMs: service?.latency_ms,
      toolKey: config.algorithmKey,
      capability: config.capability,
    },
  }
}

function normalizedSensor(asset: WorkspaceAsset) { return String(asset.sensor_type || asset.asset_kind || '').trim().toLowerCase().replace(/-/g, '_') }

export function assetMatchesExpertModality(asset: WorkspaceAsset, modality: ExpertAssetModality) {
  const sensor = normalizedSensor(asset)
  if (modality === 'rgb') return /(^|_)rgb($|_)/.test(sensor) && !sensor.includes('multi')
  return sensor.includes('multispectral') || sensor.includes('multi_spectral') || sensor.includes('m3m') || /(^|_)ms($|_)/.test(sensor)
}

function sensorLabel(asset: WorkspaceAsset, modality: ExpertAssetModality) {
  if (modality === 'rgb') return 'RGB 影像'
  return normalizedSensor(asset).includes('m3m') ? 'M3M 多光谱影像' : '多光谱影像'
}

export function mapExpertAsset(asset: WorkspaceAsset, modality: ExpertAssetModality): ExpertAssetPresentation {
  const mapped = mapAssetStatus(asset)
  const diagnostic = `${mapped.technicalDetail.rawCode || ''} ${mapped.technicalDetail.rawReason || ''}`
  const unresolved = /BAND_MAPPING_UNRESOLVED/i.test(diagnostic)
  return {
    id: asset.asset_id,
    name: asset.asset_name,
    sensorLabel: sensorLabel(asset, modality),
    status: unresolved ? 'needs_attention' : mapped.status,
    eligible: mapped.eligible && !unresolved,
    message: unresolved ? '需要确认波段信息' : mapped.eligible ? '可用于分析' : mapped.status === 'unavailable' ? '暂不可用' : '需要处理后才能用于分析',
    technical: { rawEligibility: asset.eligibility, rawReason: asset.eligibility_reason, sensorType: asset.sensor_type },
  }
}

export function validateDoseRange(mode: DoseControlMode, minimum: number | null, maximum: number | null) {
  if (mode === 'AUTO') return ''
  if (minimum === null || maximum === null || !Number.isFinite(minimum) || !Number.isFinite(maximum)) return '请输入有效的最低和最高用量。'
  if (minimum < 0) return '最低用量不能小于 0 kg/亩。'
  if (minimum > maximum) return '最低用量不能高于最高用量。'
  return ''
}

export function buildExpertDataAvailability(config: ExpertToolConfig, asset: ExpertAssetPresentation | null, hasAoi: boolean): AgentAlgorithmDataAvailability {
  return {
    has_rgb_imagery: config.assetModality === 'rgb' && Boolean(asset?.eligible),
    has_multispectral_imagery: config.assetModality === 'multispectral' && Boolean(asset?.eligible),
    has_satellite_imagery: config.key === 'satellite' && hasAoi,
    has_aoi: hasAoi,
  }
}

export function buildExpertRecommendPayload(config: ExpertToolConfig, scope: AgentAlgorithmScope, availability: AgentAlgorithmDataAvailability): AgentAlgorithmRecommendRequest {
  return { context_mode: 'farm', capability: config.capability, scope, data_availability: availability, requested_tool: config.algorithmKey as AgentToolKey }
}

export function buildExpertCreatePayload(config: ExpertToolConfig, scope: AgentAlgorithmScope, availability: AgentAlgorithmDataAvailability, asset: ExpertAssetPresentation | null, mode: DoseControlMode, minimum: number | null, maximum: number | null): ExpertCreateTaskPayload {
  return {
    context_mode: 'farm', capability: config.capability, algorithm_key: config.algorithmKey, scope, data_availability: availability,
    source: 'expert_mode', metadata: asset ? { asset_id: asset.id } : null,
    dose_control_mode: config.supportsDoseControl ? mode : 'AUTO',
    min_rate_kg_per_mu: config.supportsDoseControl && mode === 'USER_RANGE' ? minimum : null,
    max_rate_kg_per_mu: config.supportsDoseControl && mode === 'USER_RANGE' ? maximum : null,
  }
}

export function mapExpertRecommendation(raw: AgentAlgorithmToolRecommendation, expectedAlgorithmKey: string): ExpertEligibilityPresentation {
  if (raw.orchestration_decision) {
    const decision = raw.orchestration_decision
    return { status: 'needs_attention', canSubmit: false, message: decision.human_explanation,
      hasExistingTask: Boolean(decision.existing_result?.task_id), hasExistingResult: Boolean(decision.existing_result?.result_id),
      technical: { rawStatus: decision.decision_type, rawReason: raw.reason, recommendedToolKey: decision.selected_tool } }
  }
  const matches = raw.recommended_algorithm_key === expectedAlgorithmKey
  if (raw.status === 'existing_result_available') return { status: 'complete', canSubmit: false, message: '当前范围已有可信成果。', hasExistingTask: Boolean(raw.existing_task_id), hasExistingResult: Boolean(raw.existing_result_id), technical: { rawStatus: raw.status, rawReason: raw.reason, recommendedToolKey: raw.recommended_algorithm_key } }
  if (raw.status === 'existing_task_available') return { status: 'working', canSubmit: false, message: '当前范围已有分析任务。', hasExistingTask: Boolean(raw.existing_task_id), hasExistingResult: false, technical: { rawStatus: raw.status, rawReason: raw.reason, recommendedToolKey: raw.recommended_algorithm_key } }
  if (raw.can_create_task && matches) return { status: 'ready', canSubmit: true, message: '当前输入可以用于分析。', hasExistingTask: false, hasExistingResult: false, technical: { rawStatus: raw.status, rawReason: raw.reason, recommendedToolKey: raw.recommended_algorithm_key } }
  return { status: raw.status === 'task_failed' ? 'failed' : 'needs_attention', canSubmit: false, message: matches ? '当前上下文还缺少必要信息。' : '当前输入不适用于这项专业工具。', hasExistingTask: Boolean(raw.existing_task_id), hasExistingResult: Boolean(raw.existing_result_id), technical: { rawStatus: raw.status, rawReason: raw.reason, recommendedToolKey: raw.recommended_algorithm_key } }
}
