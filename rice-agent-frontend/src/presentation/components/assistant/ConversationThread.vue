<template>
  <section ref="thread" class="conversation-thread" :style="{ '--assistant-thread-safe-inset': `${composerInset}px` }" aria-label="对话内容" aria-live="polite" @scroll="rememberScroll">
    <ConversationMessage
      v-for="message in messages"
      :key="message.id"
      :message="message"
      @stop="emit('stop')"
      @retry="emit('retry', $event)"
      @edit="emit('edit', $event)"
      @evidence="emit('evidence', $event)"
      @view-result="emit('view-result', $event)"
      @open-context="emit('open-context')"
      @prompt="emit('prompt', $event)"
      @choose-tool="emit('choose-tool', $event)"
      @fresh-execution="emit('fresh-execution', $event)"
      @explain="emit('explain', $event)"
    />
    <button v-if="showReturnToLatest" type="button" class="conversation-thread__return" @click="scrollToLatest">回到最新</button>
  </section>
</template>

<script setup lang="ts">
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import ConversationMessage from './ConversationMessage.vue'
import type { ChatMessage } from '@/types/chat'

const props = withDefaults(defineProps<{ messages: ChatMessage[]; conversationId?: string | null; scopeKey?: string; composerInset?: number }>(), {
  conversationId: null, scopeKey: '', composerInset: 0,
})
const emit = defineEmits<{
  (event: 'prompt', value: string): void
  (event: 'open-context'): void
  (event: 'stop'): void
  (event: 'retry', messageId: string): void
  (event: 'edit', payload: { messageId: string; content: string }): void
  (event: 'evidence', message: ChatMessage): void
  (event: 'view-result', resultId: string): void
  (event: 'choose-tool', payload: { messageId: string; toolKey: string }): void
  (event: 'fresh-execution', messageId: string): void
  (event: 'explain', resultTitle: string): void
}>()
const thread = ref<HTMLElement | null>(null)
const showReturnToLatest = ref(false)
let restoreTimer: number | null = null

function memoryKey() { return props.scopeKey ? `rice_agent_conversation_scroll_v1:${props.scopeKey}` : '' }
function readMemory(): Record<string, number> {
  try { return JSON.parse(sessionStorage.getItem(memoryKey()) || '{}') as Record<string, number> } catch { return {} }
}
function writeMemory(top: number) {
  if (!props.conversationId || !memoryKey()) return
  try { sessionStorage.setItem(memoryKey(), JSON.stringify({ ...readMemory(), [props.conversationId]: top })) } catch { /* scroll memory is non-blocking */ }
}
function atLatest() {
  const element = thread.value
  return !element || element.scrollHeight - element.scrollTop - element.clientHeight < 36
}
function rememberScroll() {
  if (!thread.value) return
  writeMemory(thread.value.scrollTop)
  showReturnToLatest.value = !atLatest()
}
function scrollToLatest() {
  thread.value?.scrollTo({ top: thread.value.scrollHeight, behavior: 'smooth' })
  showReturnToLatest.value = false
}
async function restoreScroll() {
  await nextTick()
  if (!thread.value || !props.conversationId) return
  const top = readMemory()[props.conversationId]
  if (typeof top === 'number') thread.value.scrollTop = Math.min(top, thread.value.scrollHeight)
  else thread.value.scrollTop = thread.value.scrollHeight
  showReturnToLatest.value = !atLatest()
}

watch(() => props.messages.map(message => `${message.id}:${message.content.length}:${message.loading}`).join('|'), async () => {
  const shouldFollow = atLatest()
  await nextTick()
  if (thread.value && shouldFollow) scrollToLatest()
})
watch(() => props.conversationId, () => { if (restoreTimer) window.clearTimeout(restoreTimer); restoreTimer = window.setTimeout(() => void restoreScroll()) }, { immediate: true })
onMounted(() => void restoreScroll())
onBeforeUnmount(() => { if (restoreTimer) window.clearTimeout(restoreTimer); if (thread.value) writeMemory(thread.value.scrollTop) })
</script>

<style scoped>
.conversation-thread { display: flex; flex: 1; flex-direction: column; gap: var(--v2-space-6); min-height: 0; overflow-y: auto; padding: var(--v2-space-6) 0 max(var(--v2-space-8), var(--assistant-thread-safe-inset)); scroll-padding-bottom: var(--assistant-thread-safe-inset); }
.conversation-thread :deep(.conversation-message:first-child) { margin-top: auto; }
.conversation-thread__return { align-items: center; align-self: center; background: var(--v2-color-section-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-pill); bottom: var(--assistant-thread-safe-inset); box-shadow: var(--v2-shadow-raised); color: var(--v2-color-data-strong); display: inline-flex; font: var(--v2-type-label); justify-content: center; min-height: var(--v2-control-md); padding: 0 var(--v2-space-4); position: sticky; }
.conversation-thread__return:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
@media (max-width: 767px) { .conversation-thread { gap: var(--v2-space-5); padding-top: var(--v2-space-4); } }
</style>
