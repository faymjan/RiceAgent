import type { TechnicalDetail, UserSemanticStatus } from './status'

export type AssetUserLabel = '可用于分析' | '需要处理' | '暂不可用'

export interface AssetForUser {
  id: string
  name: string
  status: UserSemanticStatus
  label: AssetUserLabel
  eligible: boolean
  technicalDetail: TechnicalDetail
}

export interface AssetPresentation {
  assetId: string
  name: string
  modality: string
  captureDate: string
  farmId: string
  fieldId: string
  seasonId: string
  farmName: string
  fieldName: string
  seasonName: string
  scopeLabel: string
  scopeVerified: boolean
  status: UserSemanticStatus
  statusLabel: string
  blocker: string
  technical: {
    fileType?: string
    crs?: string
    qualityStatus?: string
    analysisStatus?: string
    provenanceStatus?: string
    sourceOriginStatus?: string
    scientificValidationStatus?: string
  }
}
