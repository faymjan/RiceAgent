import type { TechnicalDetail, UserSemanticStatus } from './status'

export type ArtifactPresentationGroup = 'recommended' | 'preview' | 'gis' | 'technical'

export interface ArtifactForUser {
  id: string
  name: string
  group: ArtifactPresentationGroup
  status: UserSemanticStatus
  downloadable: boolean
  downloadUrl?: string | null
  fileType?: string
  sizeBytes?: number | null
  technicalDetail: TechnicalDetail
}
