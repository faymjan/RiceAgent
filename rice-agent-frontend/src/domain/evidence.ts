import type { TechnicalDetail } from './status'

export type EvidenceCitationCapability = 'PAGE_LEVEL' | 'SOURCE_LEVEL_ONLY'

export interface EvidenceForUser {
  sourceTitle: string
  sectionPath: string
  excerpt: string
  capability: EvidenceCitationCapability
  trustedPageStart: number | null
  trustedPageEnd: number | null
  supportsCitation: boolean
  citationLabel: string | null
  documentAccessReference: string | null
  technicalDetail: TechnicalDetail
}
