import type { EvidenceForUser } from '@/domain/evidence'

export interface RawEvidenceForMapping {
  source_title?: unknown
  title?: unknown
  topic_name?: unknown
  section_path?: unknown
  content?: unknown
  snippet?: unknown
  page_start?: unknown
  page_end?: unknown
  citation_label?: unknown
  document_access_reference?: unknown
  citation_capability?: unknown
}

export function mapEvidenceForUser(raw: RawEvidenceForMapping): EvidenceForUser {
  const sourceTitle = [raw.source_title, raw.title].find(value => typeof value === 'string' && value.trim())
  const pageStart = typeof raw.page_start === 'number' && Number.isInteger(raw.page_start) ? raw.page_start : null
  const pageEnd = typeof raw.page_end === 'number' && Number.isInteger(raw.page_end) ? raw.page_end : pageStart
  const pageLevel = raw.citation_capability === 'PAGE_LEVEL'
    && pageStart !== null
    && pageEnd !== null
    && pageStart >= 1
    && pageEnd >= pageStart
  return {
    sourceTitle: typeof sourceTitle === 'string' ? sourceTitle : '来源未命名',
    sectionPath: typeof raw.section_path === 'string' ? raw.section_path : '',
    excerpt: typeof raw.content === 'string' ? raw.content : typeof raw.snippet === 'string' ? raw.snippet : '',
    capability: pageLevel ? 'PAGE_LEVEL' : 'SOURCE_LEVEL_ONLY',
    trustedPageStart: pageLevel ? pageStart : null,
    trustedPageEnd: pageLevel ? pageEnd : null,
    supportsCitation: typeof sourceTitle === 'string',
    citationLabel: pageLevel && typeof raw.citation_label === 'string' ? raw.citation_label : null,
    documentAccessReference: typeof raw.document_access_reference === 'string' && raw.document_access_reference.startsWith('/api/knowledge/')
      ? raw.document_access_reference
      : null,
    technicalDetail: {
      rawCode: typeof raw.citation_capability === 'string' ? raw.citation_capability : 'SOURCE_LEVEL_ONLY',
    },
  }
}
