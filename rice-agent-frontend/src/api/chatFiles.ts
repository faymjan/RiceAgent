import { get, post, postForm } from './client'
import type {
  ChatFileAnalyzeResponse,
  ChatFileInfo,
  ChatFileKind,
  ChatFileSourceBoundary,
  ChatFileTablePreview,
  ChatFileUploadResponse,
} from '@/types/api'

type BackendChatFile = {
  file_id: string
  filename?: string
  file_name?: string
  content_type?: string | null
  mime_type?: string | null
  extension?: string
  file_ext?: string
  size_bytes?: number
  uploaded_at?: string
  source_boundary?: ChatFileSourceBoundary
  can_be_used_for_formal_prescription?: boolean
  text_preview?: string
  table_preview?: ChatFileTablePreview | null
  summary?: string
  file_summary?: string
  warnings?: string[]
  analysis_status?: 'available' | 'limited' | 'not_found'
}

export interface UploadChatFileOptions {
  signal?: AbortSignal
}

export interface AnalyzeChatFileOptions {
  signal?: AbortSignal
}

const FILE_KIND_BY_EXT: Record<string, ChatFileKind> = {
  txt: 'text',
  md: 'text',
  csv: 'table',
  xlsx: 'table',
  docx: 'document',
  pdf: 'pdf',
  jpg: 'image',
  jpeg: 'image',
  png: 'image',
}

export const CHAT_FILE_ACCEPT = '.txt,.md,.csv,.xlsx,.docx,.pdf,.jpg,.jpeg,.png'

function normalizeExt(value: string | undefined): string {
  return (value ?? '').replace(/^\./, '').trim().toLowerCase()
}

function detectKind(ext: string): ChatFileKind {
  return FILE_KIND_BY_EXT[ext] ?? 'unknown'
}

export function mapChatFile(raw: BackendChatFile): ChatFileInfo {
  const fileExt = normalizeExt(raw.file_ext ?? raw.extension)
  return {
    file_id: raw.file_id,
    file_name: raw.file_name ?? raw.filename ?? raw.file_id,
    file_ext: fileExt,
    mime_type: raw.mime_type ?? raw.content_type ?? null,
    size_bytes: raw.size_bytes ?? 0,
    detected_file_kind: detectKind(fileExt),
    text_preview: raw.text_preview ?? '',
    table_preview: raw.table_preview ?? null,
    file_summary: raw.file_summary ?? raw.summary ?? '',
    warnings: raw.warnings ?? [],
    can_be_used_for_formal_prescription: false,
    source_boundary: 'session_upload_only',
  }
}

export async function uploadChatFile(
  file: File,
  options: UploadChatFileOptions = {},
): Promise<ChatFileUploadResponse> {
  const form = new FormData()
  form.append('file', file)
  const raw = await postForm<BackendChatFile>('/api/chat-files/upload', form, options.signal)
  return mapChatFile(raw)
}

export async function getChatFile(fileId: string, signal?: AbortSignal): Promise<ChatFileInfo> {
  const raw = await get<BackendChatFile>(`/api/chat-files/${encodeURIComponent(fileId)}`, signal)
  return mapChatFile(raw)
}

export async function analyzeChatFile(
  fileId: string,
  question?: string,
  options: AnalyzeChatFileOptions = {},
): Promise<ChatFileAnalyzeResponse> {
  const raw = await post<{ question?: string }, BackendChatFile>(
    `/api/chat-files/${encodeURIComponent(fileId)}/analyze`,
    question ? { question } : {},
    options.signal,
  )
  return {
    ...mapChatFile(raw),
    analysis_status: raw.analysis_status,
  }
}
