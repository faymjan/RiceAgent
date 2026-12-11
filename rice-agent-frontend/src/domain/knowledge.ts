import type { EvidenceForUser } from './evidence'

export interface KnowledgeDocumentForUser {
  id: string
  title: string
  originalFileName: string
  documentType: string
  crop: string | null
  region: string | null
  year: number | null
  authors: string | null
  publisher: string | null
  pageCount: number
  availabilityLabel: string
  updatedAt: string
}

export interface KnowledgeSearchResultForUser {
  id: string
  documentId: string
  title: string
  snippet: string
  evidence: EvidenceForUser
}

export interface KnowledgeReadingForUser {
  id: string
  title: string
  description: string
  metadata: Array<{ label: string; value: string }>
  evidence: EvidenceForUser
}
