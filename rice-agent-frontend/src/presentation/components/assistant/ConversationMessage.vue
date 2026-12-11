<template>
  <article class="conversation-message" :class="`conversation-message--${message.role}`">
    <template v-if="message.role === 'user'">
      <div v-if="editing" class="conversation-message__edit">
        <label :for="`edit-${message.id}`">编辑问题</label>
        <textarea :id="`edit-${message.id}`" v-model="editText" rows="3" />
        <div><AppButton size="small" variant="ghost" @click="editing = false">取消</AppButton><AppButton size="small" :disabled="!editText.trim()" @click="confirmEdit">保存并重新生成</AppButton></div>
      </div>
      <template v-else>
        <div class="conversation-message__user-bubble"><p>{{ message.content }}</p><small v-if="message.edited">已编辑</small></div>
        <div v-if="message.uploadedFiles?.length" class="conversation-message__files"><span v-for="file in message.uploadedFiles" :key="file.file_id"><Paperclip :size="13" />{{ file.file_name }}</span></div>
        <div class="conversation-message__quiet-actions"><button type="button" @click="startEdit"><Pencil :size="14" />编辑</button><button type="button" @click="copyText(message.content)"><Copy :size="14" />复制</button></div>
      </template>
    </template>

    <template v-else>
      <header class="conversation-message__assistant-header"><span><Bot :size="17" aria-hidden="true" /></span><strong>稷元·知稻</strong><small>{{ message.createdAt }}</small></header>
      <div v-if="message.loading" class="conversation-message__pending" role="status" aria-live="polite"><LoaderCircle class="spin" :size="18" />{{ message.heartbeatText || '正在处理…' }}<AppButton size="small" variant="ghost" @click="emit('stop')">停止</AppButton></div>
      <AppAlert v-if="message.error" tone="error" title="这次回答没有完成">{{ message.error }}<template #actions><AppButton size="small" variant="secondary" @click="emit('retry', message.id)">重试</AppButton></template></AppAlert>
      <AnswerContentRenderer v-if="message.content" :text="presentAssistantText(message.content)" />
      <AppAlert v-if="safety.needsNotice" tone="warning" :title="safety.title"><p>{{ safety.message }}</p><p>{{ safety.nextAction }}</p></AppAlert>

      <AgentActionPlan :plan="actionPlan" />

      <ExecutionCard
        v-if="message.assistantExecution"
        :execution="message.assistantExecution"
        @retry="emit('retry', message.id)"
        @view-data="emit('open-context')"
        @choose-tool="emit('choose-tool', { messageId: message.id, toolKey: $event })"
      />
      <AssistantResultCard
        v-if="message.assistantResult"
        :result="message.assistantResult"
        @view-result="emit('view-result', $event)"
        @fresh="emit('fresh-execution', message.id)"
        @explain="emit('explain', message.assistantResult.title)"
      />

      <AssistantEvidencePreview
        :evidence="message.evidenceList"
        :web-evidence="message.webEvidenceResults"
        @open="emit('evidence', message)"
      />

      <div v-if="!message.loading && !message.error" class="conversation-message__actions">
        <AppButton v-if="!message.loading && !message.error" size="small" variant="ghost" @click="emit('retry', message.id)"><template #leading><RefreshCw :size="14" /></template>重新生成</AppButton>
        <button type="button" class="conversation-message__copy" aria-label="复制回答" @click="copyText(message.content)"><Copy :size="15" /></button>
      </div>
      <div v-if="message.answerResult?.suggestions?.length" class="conversation-message__suggestions">
        <button v-for="suggestion in message.answerResult.suggestions.slice(0, 3)" :key="suggestion" type="button" @click="emit('prompt', suggestion)">{{ suggestion }}</button>
      </div>
    </template>
  </article>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Bot, Copy, LoaderCircle, Paperclip, Pencil, RefreshCw } from '@lucide/vue'
import { AppAlert, AppButton } from '@/design'
import AnswerContentRenderer from '@/components/rice-agent/AnswerContentRenderer.vue'
import ExecutionCard from './ExecutionCard.vue'
import AssistantResultCard from './AssistantResultCard.vue'
import AssistantEvidencePreview from './AssistantEvidencePreview.vue'
import AgentActionPlan from './AgentActionPlan.vue'
import { mapAnswerSafetyForUser } from '@/adapters/assistantSafety'
import { mapAgentActionPlan } from '@/adapters/assistantOrchestration'
import { presentAssistantText } from '@/adapters/assistantText'
import type { ChatMessage } from '@/types/chat'

const props = defineProps<{ message: ChatMessage }>()
const emit = defineEmits<{
  (event: 'stop'): void
  (event: 'retry', messageId: string): void
  (event: 'edit', payload: { messageId: string; content: string }): void
  (event: 'evidence', message: ChatMessage): void
  (event: 'view-result', resultId: string): void
  (event: 'open-context'): void
  (event: 'prompt', value: string): void
  (event: 'choose-tool', payload: { messageId: string; toolKey: string }): void
  (event: 'fresh-execution', messageId: string): void
  (event: 'explain', resultTitle: string): void
}>()
const editing = ref(false)
const editText = ref(props.message.content)
watch(() => props.message.content, value => { if (!editing.value) editText.value = value })
const safety = computed(() => props.message.answerResult ? mapAnswerSafetyForUser(props.message.answerResult) : { needsNotice: false, title: '', message: '', nextAction: '', technicalItems: [] })
const actionPlan = computed(() => mapAgentActionPlan(props.message.answerResult?.agentPlan, props.message.assistantExecution))

function startEdit() { editText.value = props.message.content; editing.value = true }
function confirmEdit() { if (!editText.value.trim()) return; editing.value = false; emit('edit', { messageId: props.message.id, content: editText.value.trim() }) }
function copyText(value: string) { if (typeof navigator !== 'undefined') void navigator.clipboard?.writeText(value) }
</script>

<style scoped>
.conversation-message { display: grid; gap: var(--v2-space-3); margin: 0 auto; max-width: var(--v2-assistant-reading); padding: 0 var(--v2-space-6); width: 100%; }
.conversation-message--user { justify-items: end; }
.conversation-message__user-bubble { background: var(--v2-color-brand-soft); border-radius: var(--v2-radius-control) var(--v2-radius-control) var(--v2-radius-small) var(--v2-radius-control); color: var(--v2-color-text-primary); max-width: 76%; padding: var(--v2-space-3) var(--v2-space-4); }
.conversation-message__user-bubble p { line-height: var(--app-type-body-large-line-height); margin: 0; white-space: pre-wrap; }
.conversation-message__user-bubble small { color: var(--app-color-text-muted); display: block; margin-top: var(--app-space-1); }
.conversation-message__files { display: flex; flex-wrap: wrap; gap: var(--app-space-2); justify-content: flex-end; }
.conversation-message__files span { align-items: center; background: var(--app-color-surface); border: 1px solid var(--app-color-border); border-radius: var(--app-radius-pill); color: var(--app-color-text-secondary); display: inline-flex; font-size: var(--app-type-caption-size); gap: var(--app-space-1); padding: var(--app-space-1) var(--app-space-2); }
.conversation-message__quiet-actions { display: flex; gap: var(--app-space-1); opacity: 0; transition: opacity var(--app-motion-fast); }
.conversation-message:hover .conversation-message__quiet-actions, .conversation-message:focus-within .conversation-message__quiet-actions { opacity: 1; }
.conversation-message__quiet-actions button, .conversation-message__copy { align-items: center; background: transparent; border-radius: var(--app-radius-1); color: var(--app-color-text-muted); display: inline-flex; font-size: var(--app-type-caption-size); gap: var(--app-space-1); min-height: 30px; padding: 0 var(--app-space-2); }
.conversation-message__quiet-actions button:hover, .conversation-message__copy:hover { background: var(--app-color-surface-muted); color: var(--app-color-text-primary); }
.conversation-message__quiet-actions button:focus-visible, .conversation-message__copy:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); opacity: 1; }
.conversation-message__edit { display: grid; gap: var(--app-space-2); width: 76%; }
.conversation-message__edit label { font-size: var(--app-type-label-size); font-weight: 600; }
.conversation-message__edit textarea { background: var(--app-color-surface); border: 1px solid var(--app-color-border-strong); border-radius: var(--app-radius-2); color: var(--app-color-text-primary); padding: var(--app-space-3); resize: vertical; }
.conversation-message__edit textarea:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.conversation-message__edit > div { display: flex; gap: var(--app-space-2); justify-content: flex-end; }
.conversation-message__assistant-header { align-items: center; display: flex; gap: var(--app-space-2); }
.conversation-message__assistant-header > span { align-items: center; background: var(--v2-color-brand-primary); border: 3px solid var(--v2-color-bg-surface); border-radius: var(--app-radius-pill); box-shadow: 0 0 0 3px var(--v2-color-ai-soft); color: var(--v2-color-text-on-brand); display: inline-flex; height: 30px; justify-content: center; width: 30px; }
.conversation-message__assistant-header small { color: var(--app-color-text-muted); margin-left: auto; }
.conversation-message__pending { align-items: center; color: var(--app-color-text-secondary); display: flex; gap: var(--app-space-2); }
.conversation-message__pending > svg { color: var(--app-color-ai); }
.conversation-message__pending .app-button { margin-left: auto; }
.conversation-message__actions { align-items: center; border-top: 1px solid var(--app-color-border); display: flex; flex-wrap: wrap; gap: var(--app-space-1); padding-top: var(--app-space-2); }
.conversation-message__copy { margin-left: auto; }
.conversation-message__suggestions { display: flex; flex-wrap: wrap; gap: var(--app-space-2); }
.conversation-message__suggestions button { background: var(--app-color-surface); border: 1px solid var(--app-color-border); border-radius: var(--app-radius-pill); color: var(--app-color-text-secondary); padding: var(--app-space-2) var(--app-space-3); }
.conversation-message__suggestions button:hover { border-color: var(--app-color-primary-border); color: var(--app-color-primary); }
.conversation-message__suggestions button:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.spin { animation: message-spin var(--app-motion-slow) linear infinite; }
@keyframes message-spin { to { transform: rotate(360deg); } }
@media (max-width: 767px) {
  .conversation-message { padding: var(--app-space-4) var(--app-space-3); }
  .conversation-message__user-bubble, .conversation-message__edit { max-width: 92%; width: 92%; }
  .conversation-message__quiet-actions { opacity: 1; }
  .conversation-message__quiet-actions button, .conversation-message__copy { min-height: var(--v2-touch-target-min); }
  .conversation-message__copy { justify-content: center; min-width: var(--v2-touch-target-min); }
}
</style>
