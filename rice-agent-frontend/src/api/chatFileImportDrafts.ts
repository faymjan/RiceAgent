import { get, post } from './client'
import type {
  ChatFileImportDraft,
  ChatFileImportDraftConfirmRequest,
  ChatFileImportDraftConfirmResponse,
  ChatFileImportDraftRequest,
} from '@/types/api'

export async function createChatFileImportDraft(
  fileId: string,
  request: ChatFileImportDraftRequest = {},
  signal?: AbortSignal,
): Promise<ChatFileImportDraft> {
  return post<ChatFileImportDraftRequest, ChatFileImportDraft>(
    `/api/chat-files/${encodeURIComponent(fileId)}/import-draft`,
    {
      target_type: request.target_type ?? 'auto',
      farm_id: request.farm_id ?? null,
      field_id: request.field_id ?? null,
      season_id: request.season_id ?? null,
    },
    signal,
  )
}

export function getChatFileImportDraft(
  draftId: string,
  signal?: AbortSignal,
): Promise<ChatFileImportDraft> {
  return get<ChatFileImportDraft>(
    `/api/chat-file-import-drafts/${encodeURIComponent(draftId)}`,
    signal,
  )
}

export function confirmChatFileImportDraft(
  draftId: string,
  request: ChatFileImportDraftConfirmRequest,
  signal?: AbortSignal,
): Promise<ChatFileImportDraftConfirmResponse> {
  return post<ChatFileImportDraftConfirmRequest, ChatFileImportDraftConfirmResponse>(
    `/api/chat-file-import-drafts/${encodeURIComponent(draftId)}/confirm`,
    request,
    signal,
  )
}
