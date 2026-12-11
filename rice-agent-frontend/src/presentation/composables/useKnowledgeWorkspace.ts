import { computed, ref } from 'vue'
import { listKnowledgeDocuments, searchKnowledge } from '@/api/knowledge'
import { mapKnowledgeDocument, mapKnowledgeSearchHit, readingFromDocument, readingFromSearchResult } from '@/adapters/knowledge'
import type { KnowledgeDocumentForUser, KnowledgeReadingForUser, KnowledgeSearchResultForUser } from '@/domain/knowledge'
import { useAuthStore } from '@/stores/auth'
import { ApiRequestError } from '@/api/client'

const documents = ref<KnowledgeDocumentForUser[]>([])
const results = ref<KnowledgeSearchResultForUser[]>([])
const activeReading = ref<KnowledgeReadingForUser | null>(null)
const loadingDocuments = ref(false)
const searching = ref(false)
const error = ref('')
const failureKind = ref<'none' | 'unavailable' | 'unauthorized'>('none')
const lastQuery = ref('')
let activeScope = ''
let requestEpoch = 0
let documentController: AbortController | null = null
let searchController: AbortController | null = null

function resetState(scope: string) {
  requestEpoch += 1
  documentController?.abort()
  searchController?.abort()
  activeScope = scope
  documents.value = []
  results.value = []
  activeReading.value = null
  loadingDocuments.value = false
  searching.value = false
  error.value = ''
  failureKind.value = 'none'
  lastQuery.value = ''
}

export function useKnowledgeWorkspace() {
  const auth = useAuthStore()
  const currentScope = () => auth.authStatus === 'authenticated' ? `${auth.currentUser?.id ?? ''}:${auth.currentOrg?.id ?? ''}` : ''
  if (activeScope !== currentScope()) resetState(currentScope())

  function responseIsCurrent(epoch: number, scope: string) {
    return epoch === requestEpoch && scope === currentScope() && auth.authStatus === 'authenticated'
  }

  async function loadDocuments(force = false) {
    const scope = currentScope()
    if (!scope) return false
    if (activeScope !== scope) resetState(scope)
    if (!force && documents.value.length) return true
    const epoch = ++requestEpoch
    documentController?.abort()
    documentController = new AbortController()
    loadingDocuments.value = true
    error.value = ''
    failureKind.value = 'none'
    try {
      const response = await listKnowledgeDocuments(documentController.signal)
      if (!responseIsCurrent(epoch, scope)) return false
      documents.value = response.items.map(mapKnowledgeDocument)
      if (!activeReading.value && documents.value.length) activeReading.value = readingFromDocument(documents.value[0])
      return true
    } catch (cause) {
      if (!responseIsCurrent(epoch, scope) || (cause instanceof Error && cause.name === 'AbortError')) return false
      failureKind.value = cause instanceof ApiRequestError && (cause.status === 401 || cause.status === 403) ? 'unauthorized' : 'unavailable'
      error.value = failureKind.value === 'unauthorized'
        ? '当前账号暂时无法查看这批资料。请返回并选择有权限的工作范围。'
        : '资料暂时无法加载，请稍后重试。'
      return false
    } finally {
      if (responseIsCurrent(epoch, scope)) loadingDocuments.value = false
    }
  }

  async function runSearch(query: string) {
    const normalized = query.trim()
    if (!normalized) {
      results.value = []
      lastQuery.value = ''
      return false
    }
    const scope = currentScope()
    if (!scope) return false
    if (activeScope !== scope) resetState(scope)
    const epoch = ++requestEpoch
    searchController?.abort()
    searchController = new AbortController()
    searching.value = true
    error.value = ''
    failureKind.value = 'none'
    lastQuery.value = normalized
    try {
      const response = await searchKnowledge(normalized, searchController.signal)
      if (!responseIsCurrent(epoch, scope)) return false
      results.value = response.results.map(mapKnowledgeSearchHit)
      activeReading.value = results.value.length ? readingFromSearchResult(results.value[0]) : null
      return true
    } catch (cause) {
      if (!responseIsCurrent(epoch, scope) || (cause instanceof Error && cause.name === 'AbortError')) return false
      failureKind.value = cause instanceof ApiRequestError && (cause.status === 401 || cause.status === 403) ? 'unauthorized' : 'unavailable'
      error.value = failureKind.value === 'unauthorized'
        ? '当前账号暂时无法查看这批资料。请返回并选择有权限的工作范围。'
        : '检索暂时无法完成，请稍后重试。'
      results.value = []
      return false
    } finally {
      if (responseIsCurrent(epoch, scope)) searching.value = false
    }
  }

  function selectDocument(document: KnowledgeDocumentForUser) {
    activeReading.value = readingFromDocument(document)
  }

  function selectResult(result: KnowledgeSearchResultForUser) {
    activeReading.value = readingFromSearchResult(result)
  }

  return {
    documents,
    results,
    activeReading,
    loadingDocuments,
    searching,
    error,
    failureKind,
    lastQuery,
    evidence: computed(() => activeReading.value ? [activeReading.value.evidence] : []),
    loadDocuments,
    runSearch,
    selectDocument,
    selectResult,
  }
}
