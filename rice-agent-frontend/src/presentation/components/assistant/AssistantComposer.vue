<template>
  <footer ref="root" class="assistant-composer" :class="`assistant-composer--${variant}`" aria-label="消息输入区">
    <div class="assistant-composer__inner">
      <div v-if="files.length || drafts.length" class="assistant-composer__attachments" aria-label="本次消息附件">
        <article v-for="file in files" :key="file.file_id" class="attachment-chip">
          <FileText :size="16" aria-hidden="true" />
          <span><strong>{{ file.file_name }}</strong><small>仅用于本次会话分析</small></span>
          <AppButton v-if="canDraft(file)" size="small" variant="ghost" :loading="workingDraftId === file.file_id" @click="emit('create-draft', file.file_id)">生成导入草稿</AppButton>
          <AppIconButton :label="`移除 ${file.file_name}`" size="small" variant="ghost" @click="emit('remove-file', file.file_id)"><X :size="15" /></AppIconButton>
        </article>
        <article v-for="draft in drafts" :key="draft.draft_id" class="attachment-chip attachment-chip--draft">
          <ClipboardCheck :size="16" aria-hidden="true" />
          <span><strong>导入草稿 · {{ draftLabel(draft.target_type) }}</strong><small>{{ draft.missing_required_fields.length ? `还缺：${draft.missing_required_fields.join('、')}` : '确认后才会写入正式记录' }}</small></span>
          <AppButton v-if="canConfirm(draft)" size="small" variant="secondary" :loading="workingDraftId === draft.draft_id" :disabled="Boolean(confirmResults[draft.draft_id])" @click="emit('confirm-draft', draft.draft_id)">{{ confirmResults[draft.draft_id] ? '已确认' : '确认导入' }}</AppButton>
        </article>
      </div>

      <div class="assistant-composer__box" :class="{ 'assistant-composer__box--pending': pending }">
        <textarea
          ref="textarea"
          :value="modelValue"
          rows="1"
          aria-label="告诉 AI 你想了解或完成什么"
          :aria-describedby="error || speechError ? 'assistant-composer-error' : undefined"
          placeholder="告诉我你想了解或完成什么……"
          :disabled="pending"
          @input="onInput"
          @keydown.enter.exact.prevent="submit"
        />
        <div class="assistant-composer__actions">
          <div class="assistant-composer__menu-wrap">
            <AppIconButton label="添加附件或工具" variant="ghost" :aria-expanded="menuOpen" :disabled="pending || uploading" @click="menuOpen = !menuOpen"><Plus :size="19" /></AppIconButton>
            <div v-if="menuOpen" class="assistant-composer__menu" role="menu">
              <button type="button" role="menuitem" @click="chooseFile"><Paperclip :size="17" />上传会话文件</button>
              <button type="button" role="menuitemcheckbox" :aria-checked="useWeb" @click="useWeb = !useWeb"><Globe2 :size="17" />{{ useWeb ? '已启用联网资料' : '本次使用联网资料' }}</button>
            </div>
            <input ref="fileInput" class="assistant-composer__file-input" type="file" :accept="accept" tabindex="-1" aria-label="选择要上传的文件" @change="fileChanged" />
          </div>
          <AppIconButton :label="recording ? '停止录音' : '开始语音输入'" variant="ghost" :disabled="pending || transcribing || !speechSupported" @click="emit('toggle-speech')">
            <Square v-if="recording" :size="17" />
            <LoaderCircle v-else-if="transcribing" class="spin" :size="18" />
            <Mic v-else :size="18" />
          </AppIconButton>
          <span v-if="useWeb" class="assistant-composer__tool-state"><Globe2 :size="14" />联网资料</span>
          <span class="assistant-composer__spacer" />
          <AppIconButton v-if="pending" label="停止生成" variant="danger" @click="emit('stop')"><Square :size="17" /></AppIconButton>
          <AppIconButton v-else label="发送消息" :disabled="!modelValue.trim() || uploading" @click="submit"><Send :size="18" /></AppIconButton>
        </div>
      </div>
      <p v-if="error || speechError" id="assistant-composer-error" class="assistant-composer__error" role="alert">{{ error || speechError }}</p>
      <p class="assistant-composer__note">AI 回答可能存在局限；涉及处方与执行时会继续检查数据和安全边界。</p>
    </div>
  </footer>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ClipboardCheck, FileText, Globe2, LoaderCircle, Mic, Paperclip, Plus, Send, Square, X } from '@lucide/vue'
import { AppButton, AppIconButton } from '@/design'
import type { ChatFileImportDraft, ChatFileImportDraftConfirmResponse, ChatFileInfo, ChatFileImportDraftTargetType } from '@/types/api'

const props = withDefaults(defineProps<{
  modelValue: string
  pending?: boolean
  uploading?: boolean
  files?: ChatFileInfo[]
  drafts?: ChatFileImportDraft[]
  confirmResults?: Record<string, ChatFileImportDraftConfirmResponse>
  workingDraftId?: string
  error?: string
  speechSupported?: boolean
  recording?: boolean
  transcribing?: boolean
  speechError?: string
  accept?: string
  variant?: 'home' | 'conversation'
}>(), {
  pending: false, uploading: false, files: () => [], drafts: () => [], confirmResults: () => ({}),
  workingDraftId: '', error: '', speechSupported: false, recording: false, transcribing: false, speechError: '',
  accept: '.txt,.md,.csv,.xlsx,.docx,.pdf,.jpg,.jpeg,.png',
  variant: 'conversation',
})
const emit = defineEmits<{
  (event: 'update:modelValue', value: string): void
  (event: 'submit', payload: { query: string; useWeb: boolean }): void
  (event: 'stop'): void
  (event: 'upload-file', file: File): void
  (event: 'remove-file', fileId: string): void
  (event: 'create-draft', fileId: string): void
  (event: 'confirm-draft', draftId: string): void
  (event: 'toggle-speech'): void
  (event: 'resize', height: number): void
}>()
const root = ref<HTMLElement | null>(null)
const textarea = ref<HTMLTextAreaElement | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const menuOpen = ref(false)
const useWeb = ref(false)

function submit() {
  if (props.pending || !props.modelValue.trim()) return
  emit('submit', { query: props.modelValue.trim(), useWeb: useWeb.value })
}
function resizeTextarea() {
  if (!textarea.value) return
  textarea.value.style.height = 'auto'
  textarea.value.style.height = `${Math.min(Math.max(textarea.value.scrollHeight, 56), 180)}px`
}
function onInput(event: Event) {
  emit('update:modelValue', (event.target as HTMLTextAreaElement).value)
  resizeTextarea()
}
function chooseFile() { menuOpen.value = false; fileInput.value?.click() }
function fileChanged(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (file) emit('upload-file', file)
  input.value = ''
}
function canDraft(file: ChatFileInfo) { return ['table', 'document'].includes(file.detected_file_kind) }
function canConfirm(draft: ChatFileImportDraft) { return ['farm_operation_record', 'fertilizer_record'].includes(draft.target_type) && !draft.missing_required_fields.length }
function draftLabel(type: ChatFileImportDraftTargetType) {
  return ({ fertilizer_record: '施肥记录', farm_operation_record: '农事记录', soil_sample_record: '土壤样本', yield_record: '产量记录', auto: '自动识别', unknown: '待确认' } as Record<string, string>)[type] || '待确认'
}
function focus() { textarea.value?.focus({ preventScroll: true }) }
function setText(value: string) { emit('update:modelValue', value); focus() }
let observer: ResizeObserver | null = null
onMounted(() => {
  resizeTextarea()
  if (!root.value || typeof ResizeObserver === 'undefined') return
  observer = new ResizeObserver(([entry]) => emit('resize', Math.ceil(entry.borderBoxSize[0]?.blockSize || entry.contentRect.height)))
  observer.observe(root.value)
})
onBeforeUnmount(() => observer?.disconnect())
watch(() => props.modelValue, () => void nextTick(resizeTextarea))
defineExpose({ focus, setText })
</script>

<style scoped>
.assistant-composer { background: transparent; bottom: 0; padding: var(--v2-space-3) var(--v2-space-6) var(--v2-space-4); pointer-events: none; position: sticky; z-index: 4; }
.assistant-composer__inner { margin: 0 auto; max-width: var(--v2-assistant-composer); }
.assistant-composer__inner, .assistant-composer__inner * { pointer-events: auto; }
.assistant-composer__attachments { display: grid; gap: var(--app-space-2); margin-bottom: var(--app-space-2); }
.attachment-chip { align-items: center; background: var(--app-color-surface); border: 1px solid var(--app-color-border); border-radius: var(--app-radius-2); display: flex; gap: var(--app-space-2); padding: var(--app-space-2) var(--app-space-3); }
.attachment-chip--draft { border-color: var(--app-color-data-border); }
.attachment-chip > svg { color: var(--app-color-data); flex: 0 0 auto; }
.attachment-chip > span { display: grid; flex: 1; min-width: 0; }
.attachment-chip strong { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.attachment-chip small { color: var(--app-color-text-muted); }
.assistant-composer__box { background: color-mix(in srgb, var(--v2-color-bg-surface) 94%, transparent); border: var(--v2-border-strong); border-radius: var(--v2-radius-overlay); box-shadow: inset 0 1px 0 var(--v2-color-bg-surface), var(--v2-shadow-raised); padding: var(--v2-space-3); transition: border-color var(--app-motion-fast), box-shadow var(--app-motion-fast); }
.assistant-composer--home .assistant-composer__box { box-shadow: inset 0 1px 0 var(--v2-color-bg-surface), 0 8px 24px color-mix(in srgb, var(--v2-color-text-primary) 8%, transparent); }
.assistant-composer__box:focus-within { border-color: var(--v2-color-brand-primary); box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.assistant-composer__box--pending { border-color: var(--app-color-primary-border); }
.assistant-composer textarea { background: transparent; border: 0; color: var(--app-color-text-primary); font: var(--app-type-body-weight) var(--app-type-body-large-size)/var(--app-type-body-large-line-height) var(--app-font-family); max-height: 180px; min-height: 56px; outline: 0; resize: none; width: 100%; }
.assistant-composer textarea::placeholder { color: var(--app-color-text-muted); }
.assistant-composer__actions { align-items: center; display: flex; gap: var(--app-space-1); }
.assistant-composer__menu-wrap { position: relative; }
.assistant-composer__menu { background: var(--app-color-surface); border: 1px solid var(--app-color-border); border-radius: var(--app-radius-2); bottom: calc(100% + var(--app-space-2)); box-shadow: var(--app-shadow-2); display: grid; left: 0; min-width: 210px; padding: var(--app-space-2); position: absolute; }
.assistant-composer__menu button { align-items: center; background: transparent; border-radius: var(--app-radius-2); color: var(--app-color-text-secondary); display: flex; gap: var(--app-space-2); min-height: 40px; padding: 0 var(--app-space-3); text-align: left; }
.assistant-composer__menu button:hover { background: var(--app-color-surface-muted); }
.assistant-composer__menu button:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.assistant-composer__file-input { height: 1px; opacity: 0; pointer-events: none; position: absolute; width: 1px; }
.assistant-composer__tool-state { align-items: center; background: var(--app-color-data-subtle); border-radius: var(--app-radius-pill); color: var(--app-color-data); display: inline-flex; font-size: var(--app-type-caption-size); gap: var(--app-space-1); padding: var(--app-space-1) var(--app-space-2); }
.assistant-composer__spacer { flex: 1; }
.assistant-composer__error { color: var(--app-color-error); font-size: var(--app-type-caption-size); margin: var(--app-space-2) 0 0; }
.assistant-composer__note { color: var(--app-color-text-muted); font-size: var(--app-type-caption-size); margin: var(--app-space-2) 0 0; text-align: center; }
.spin { animation: assistant-spin var(--app-motion-slow) linear infinite; }
@keyframes assistant-spin { to { transform: rotate(360deg); } }
@media (max-width: 767px) {
  .assistant-composer { padding: var(--app-space-2) var(--app-space-3) var(--app-space-3); }
  .attachment-chip { align-items: flex-start; flex-wrap: wrap; }
  .attachment-chip > span { min-width: 160px; }
  .assistant-composer__note { display: none; }
}
</style>
