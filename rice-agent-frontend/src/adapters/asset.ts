import type { AssetForUser, AssetPresentation } from '@/domain/asset'
import type { UserSemanticStatus } from '@/domain/status'
import type { ImageryAssetPublic } from '@/types/imagery'
import type { WorkspaceAsset } from '@/types/agentWorkspace'
import { mapEligibilityForUser } from './eligibility'

export interface RawAssetForMapping {
  asset_id?: unknown
  asset_name?: unknown
  status?: unknown
  eligibility?: unknown
  eligibility_reason?: unknown
  quality_status?: unknown
  analysis_status?: unknown
}

export function mapAssetStatus(raw: RawAssetForMapping): AssetForUser {
  const eligibility = mapEligibilityForUser({
    code: raw.eligibility ?? raw.quality_status ?? raw.analysis_status ?? raw.status,
    reason: raw.eligibility_reason,
  })
  return {
    id: typeof raw.asset_id === 'string' ? raw.asset_id : '',
    name: typeof raw.asset_name === 'string' ? raw.asset_name : '影像资产',
    status: eligibility.status,
    label: eligibility.status === 'ready' ? '可用于分析' : eligibility.status === 'unavailable' ? '暂不可用' : '需要处理',
    eligible: eligibility.eligible,
    technicalDetail: {
      ...eligibility.technicalDetail,
      rawStatus: typeof raw.status === 'string' ? raw.status : undefined,
    },
  }
}

export interface AssetScopePresentationInput {
  farmName?: string
  fieldName?: string
  seasonName?: string
  verified: boolean
}

export function assetModalityLabel(sensorType: unknown): string {
  if (typeof sensorType !== 'string' || !sensorType.trim()) return '类型未登记'
  const value = sensorType.trim()
  const normalized = value.toLowerCase().replace(/-/g, '_')
  if (normalized === 'rgb' || normalized === 'rgb_uav') return 'RGB 正射影像'
  if (normalized === 'rgb_handheld') return 'RGB 手持影像'
  if (normalized === 'other_rgb') return '其他 RGB 影像'
  if (normalized.includes('m3m') || normalized.includes('multispectral')) return 'M3M 多光谱影像'
  if (normalized.includes('satellite') || normalized.includes('sentinel')) return '卫星遥感影像'
  return value
}

export function mapCatalogAssetForUser(
  raw: ImageryAssetPublic,
  scope: AssetScopePresentationInput,
  readiness?: WorkspaceAsset,
): AssetPresentation {
  const modality = assetModalityLabel(raw.sensor_type)
  const mapped = readiness ? mapAssetStatus({
    asset_id: readiness.asset_id,
    asset_name: readiness.asset_name,
    status: readiness.status,
    eligibility: readiness.eligibility,
    eligibility_reason: readiness.eligibility_reason,
  }) : null
  const diagnostic = `${mapped?.technicalDetail.rawCode || ''} ${mapped?.technicalDetail.rawReason || ''}`
  const bandUnresolved = /BAND_MAPPING_UNRESOLVED|波段映射/i.test(diagnostic)
  const scopeLabel = scope.verified
    ? [scope.farmName, scope.fieldName, scope.seasonName].filter(Boolean).join(' · ')
    : '授权范围信息未完整登记'
  let status: UserSemanticStatus = mapped?.status || 'unavailable'
  let statusLabel = mapped?.label || '就绪状态暂不可用'
  let blocker = ''
  if (!scope.verified) {
    status = 'needs_attention'
    statusLabel = '范围信息需要处理'
    blocker = '资产已通过授权接口返回，但 Farm、Field 与生产季关系未能完整核对。'
  } else if (!readiness) {
    status = 'unavailable'
    statusLabel = '就绪状态暂不可用'
    blocker = '当前未能从受控工作上下文确认这项资产的分析就绪状态。'
  } else if (bandUnresolved) {
    status = 'needs_attention'
    statusLabel = '需要确认波段信息'
    blocker = '波段对应关系尚未确认，当前不能用于多光谱处方分析。'
  } else if (!mapped?.eligible) {
    blocker = '当前资产尚未满足正式分析条件，请在发起分析前查看资格说明。'
  }
  return {
    assetId: raw.asset_id,
    name: raw.asset_name || modality,
    modality,
    captureDate: raw.capture_date || '',
    farmId: raw.farm_id,
    fieldId: raw.field_id,
    seasonId: raw.season_id,
    farmName: scope.farmName || '',
    fieldName: scope.fieldName || '',
    seasonName: scope.seasonName || '',
    scopeLabel,
    scopeVerified: scope.verified,
    status,
    statusLabel,
    blocker,
    technical: {
      fileType: raw.file_type,
      crs: raw.crs || undefined,
      qualityStatus: raw.quality_status,
      analysisStatus: raw.analysis_status,
      provenanceStatus: raw.provenance_status,
      sourceOriginStatus: raw.source_origin_status,
      scientificValidationStatus: raw.scientific_validation_status,
    },
  }
}
