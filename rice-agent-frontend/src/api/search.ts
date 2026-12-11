import { post } from './client'
import type { SearchRequest, SearchResponse } from '@/types/api'
import type { EvidenceItem } from '@/types/riceAgent'

export interface SearchParams {
  query: string
  top_k?: number
  signal?: AbortSignal
}

export async function callSearch(params: SearchParams): Promise<EvidenceItem[]> {
  const body: SearchRequest = {
    query: params.query,
    top_k: params.top_k ?? 8,
  }
  const raw = await post<SearchRequest, SearchResponse>('/api/search', body, params.signal)
  return raw.results.map((item) => ({
    source_title: item.source_title ?? '未知来源',
    topic_name: item.topic_name ?? '',
    section_path: item.section_path ?? '',
    score: typeof item.score === 'number' ? item.score : 0,
    content: item.content ?? '',
  }))
}
