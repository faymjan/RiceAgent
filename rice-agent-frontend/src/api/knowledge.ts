import { get, post } from './client'

export interface KnowledgeDocumentDto {
  document_id: string
  source_id: string | null
  asset_id: string | null
  original_file_name: string
  title: string
  document_type: string
  crop: string | null
  region: string | null
  year: number | null
  authors: string | null
  publisher_or_organization: string | null
  standard_number: string | null
  language: string
  knowledge_status: string
  ingestion_status: string
  current_version_id: string | null
  page_count: number
  file_size: number
  version_number: number | null
  created_at: string
  updated_at: string
}

export interface KnowledgeSearchHitDto {
  document_id: string
  document_version_id: string
  chunk_id: string
  title: string
  page_start: number
  page_end: number
  snippet: string
  retrieval_score: number
  citation_label: string
  document_access_reference: string
  knowledge_status: string
  version_number: number
}

export interface KnowledgeDocumentListDto { total: number; items: KnowledgeDocumentDto[] }
export interface KnowledgeSearchResponseDto { results: KnowledgeSearchHitDto[]; total: number; retrieval_mode: string; live_embedding_status: string }

export function listKnowledgeDocuments(signal?: AbortSignal) {
  return get<KnowledgeDocumentListDto>('/api/knowledge/documents', signal)
}

export function searchKnowledge(query: string, signal?: AbortSignal) {
  return post<{ query: string; top_k: number }, KnowledgeSearchResponseDto>('/api/knowledge/search', { query, top_k: 12 }, signal)
}
