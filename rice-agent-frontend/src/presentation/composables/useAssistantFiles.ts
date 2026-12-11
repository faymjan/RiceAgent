import { onBeforeUnmount, ref, watch } from 'vue'
import { uploadChatFile } from '@/api/chatFiles'
import { confirmChatFileImportDraft, createChatFileImportDraft } from '@/api/chatFileImportDrafts'
import type { ChatFileImportDraft, ChatFileImportDraftConfirmResponse, ChatFileInfo } from '@/types/api'
import { useContextStore } from '@/stores/context'
import { useConversationStore } from '@/stores/conversation'

export function useAssistantFiles() {
  const contextStore = useContextStore()
  const conversationStore = useConversationStore()
  const files = ref<ChatFileInfo[]>([])
  const drafts = ref<ChatFileImportDraft[]>([])
  const confirmResults = ref<Record<string, ChatFileImportDraftConfirmResponse>>({})
  const uploading = ref(false)
  const workingDraftId = ref('')
  const error = ref('')
  let controller: AbortController | null = null
  let epoch = 0

  function begin() {
    epoch += 1
    controller?.abort()
    controller = new AbortController()
    return { epoch, signal: controller.signal }
  }

  function reset() {
    epoch += 1
    controller?.abort()
    controller = null
    files.value = []
    drafts.value = []
    confirmResults.value = {}
    uploading.value = false
    workingDraftId.value = ''
    error.value = ''
  }

  async function upload(file: File) {
    const request = begin()
    uploading.value = true
    error.value = ''
    try {
      const uploaded = await uploadChatFile(file, { signal: request.signal })
      if (request.epoch !== epoch) return false
      files.value = [...files.value.filter(item => item.file_id !== uploaded.file_id), uploaded]
      return true
    } catch (cause) {
      if (request.epoch !== epoch || (cause instanceof Error && cause.name === 'AbortError')) return false
      error.value = '文件上传没有完成，请检查文件后重试。'
      return false
    } finally {
      if (request.epoch === epoch) uploading.value = false
    }
  }

  function remove(fileId: string) {
    files.value = files.value.filter(file => file.file_id !== fileId)
    drafts.value = drafts.value.filter(draft => draft.file_id !== fileId)
  }

  async function createDraft(fileId: string) {
    const request = begin()
    workingDraftId.value = fileId
    error.value = ''
    try {
      const draft = await createChatFileImportDraft(fileId, {
        target_type: 'auto',
        farm_id: contextStore.selection.farmId || null,
        field_id: contextStore.selection.fieldId || null,
        season_id: contextStore.selection.seasonId || null,
      }, request.signal)
      if (request.epoch !== epoch) return false
      drafts.value = [...drafts.value.filter(item => item.draft_id !== draft.draft_id && item.file_id !== draft.file_id), draft]
      return true
    } catch (cause) {
      if (request.epoch !== epoch || (cause instanceof Error && cause.name === 'AbortError')) return false
      error.value = '导入草稿没有生成，请稍后重试。'
      return false
    } finally {
      if (request.epoch === epoch) workingDraftId.value = ''
    }
  }

  async function confirmDraft(draftId: string) {
    const { farmId, fieldId, seasonId } = contextStore.selection
    if (!farmId || !fieldId || !seasonId) {
      error.value = '确认导入前，请先选择完整的农场、田块和生产季。'
      return false
    }
    const request = begin()
    workingDraftId.value = draftId
    error.value = ''
    try {
      const result = await confirmChatFileImportDraft(draftId, { farm_id: farmId, field_id: fieldId, season_id: seasonId, confirm_write: true }, request.signal)
      if (request.epoch !== epoch) return false
      confirmResults.value = { ...confirmResults.value, [draftId]: result }
      return true
    } catch (cause) {
      if (request.epoch !== epoch || (cause instanceof Error && cause.name === 'AbortError')) return false
      error.value = '正式导入没有完成，请检查数据后重试。'
      return false
    } finally {
      if (request.epoch === epoch) workingDraftId.value = ''
    }
  }

  watch([
    () => conversationStore.activeConversationId,
    () => contextStore.selection.farmId,
    () => contextStore.selection.fieldId,
    () => contextStore.selection.seasonId,
  ], reset)
  onBeforeUnmount(reset)

  return { files, drafts, confirmResults, uploading, workingDraftId, error, upload, remove, createDraft, confirmDraft, reset }
}
