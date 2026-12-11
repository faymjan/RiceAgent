import { mapEvidenceForUser } from './evidence'
import type { KnowledgeDocumentForUser, KnowledgeReadingForUser, KnowledgeSearchResultForUser } from '@/domain/knowledge'
import type { KnowledgeDocumentDto, KnowledgeSearchHitDto } from '@/api/knowledge'

const STATUS_LABELS: Record<string, string> = {
  AVAILABLE: '可阅读',
  LIMITED: '部分可用',
  CANDIDATE: '处理中',
  REJECTED: '不可用',
  SUPERSEDED: '已有新版本',
}
const DOCUMENT_TYPE_LABELS: Record<string, string> = {
  TECHNICAL_GUIDE: '技术指南',
  PRODUCTION_MANUAL: '生产手册',
  REFERENCE: '参考资料',
  STANDARD: '技术标准',
  RESEARCH_PAPER: '研究资料',
  OTHER: '其他资料',
}

export function mapKnowledgeDocument(raw: KnowledgeDocumentDto): KnowledgeDocumentForUser {
  return {
    id: raw.document_id,
    title: raw.title,
    originalFileName: raw.original_file_name,
    documentType: DOCUMENT_TYPE_LABELS[raw.document_type] ?? '知识资料',
    crop: raw.crop,
    region: raw.region,
    year: raw.year,
    authors: raw.authors,
    publisher: raw.publisher_or_organization,
    pageCount: raw.page_count,
    availabilityLabel: STATUS_LABELS[raw.knowledge_status] ?? '状态待确认',
    updatedAt: raw.updated_at,
  }
}

export function mapKnowledgeSearchHit(raw: KnowledgeSearchHitDto): KnowledgeSearchResultForUser {
  return {
    id: raw.chunk_id,
    documentId: raw.document_id,
    title: raw.title,
    snippet: raw.snippet,
    evidence: mapEvidenceForUser({
      title: raw.title,
      section_path: '',
      snippet: raw.snippet,
      page_start: raw.page_start,
      page_end: raw.page_end,
      citation_label: raw.citation_label,
      document_access_reference: raw.document_access_reference,
      citation_capability: 'PAGE_LEVEL',
    }),
  }
}

export function readingFromSearchResult(result: KnowledgeSearchResultForUser): KnowledgeReadingForUser {
  return {
    id: result.id,
    title: result.title,
    description: result.snippet,
    metadata: [{ label: '引用范围', value: result.evidence.citationLabel ?? '已核验页级来源' }],
    evidence: result.evidence,
  }
}

export function readingFromDocument(document: KnowledgeDocumentForUser): KnowledgeReadingForUser {
  const metadata = [
    { label: '文档类型', value: document.documentType },
    document.publisher ? { label: '发布机构', value: document.publisher } : null,
    document.authors ? { label: '作者', value: document.authors } : null,
    document.year ? { label: '年份', value: String(document.year) } : null,
    document.region ? { label: '地区', value: document.region } : null,
    document.crop ? { label: '作物', value: document.crop } : null,
    document.pageCount ? { label: '页数', value: `${document.pageCount} 页` } : null,
  ].filter((item): item is { label: string; value: string } => item !== null)
  return {
    id: document.id,
    title: document.title,
    description: '该文档可在当前组织的知识范围内浏览。选择具体搜索结果后，页面才会显示经过后端确认的可信页码。',
    metadata,
    evidence: mapEvidenceForUser({
      source_title: document.title,
      content: '文档级来源信息；当前选择没有指向经过核验的具体页码。',
      citation_capability: 'SOURCE_LEVEL_ONLY',
      document_access_reference: `/api/knowledge/documents/${encodeURIComponent(document.id)}/file`,
    }),
  }
}
