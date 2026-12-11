<template>
  <section class="conversation-sidebar" aria-label="对话列表">
    <header class="conversation-sidebar__header">
      <div><strong>对话</strong><span>围绕当前农田持续工作</span></div>
      <AppIconButton v-if="closable" label="关闭对话列表" variant="ghost" @click="emit('close')"><X :size="18" /></AppIconButton>
    </header>

    <AppButton class="conversation-sidebar__new" @click="emit('new')">
      <template #leading><Plus :size="17" /></template>
      新建对话
    </AppButton>
    <label class="conversation-sidebar__search">
      <Search :size="16" aria-hidden="true" />
      <span class="sr-only">搜索对话</span>
      <input v-model.trim="searchQuery" type="search" placeholder="搜索对话" />
    </label>

    <nav class="conversation-sidebar__groups" aria-label="历史对话">
      <section v-for="group in groups" :key="group.label" class="conversation-group">
        <h2>{{ group.label }}</h2>
        <button
          v-for="conversation in group.items"
          :key="conversation.id"
          type="button"
          class="conversation-item"
          :class="{ 'conversation-item--active': conversation.id === activeConversationId }"
          :aria-current="conversation.id === activeConversationId ? 'page' : undefined"
          @click="emit('select', conversation.id)"
        >
          <span class="conversation-item__text"><strong>{{ conversation.title }}</strong><small>{{ timeLabel(conversation.updatedAt) }}</small></span>
          <Check v-if="conversation.id === activeConversationId" :size="15" aria-hidden="true" />
        </button>
      </section>
      <p v-if="!filteredSummaries.length" class="conversation-sidebar__empty">{{ searchQuery ? '没有匹配的对话。' : '还没有保存的对话。' }}</p>
    </nav>
  </section>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { Check, Plus, Search, X } from '@lucide/vue'
import { AppButton, AppIconButton } from '@/design'
import type { ConversationSummary } from '@/domain/conversation'

const props = withDefaults(defineProps<{
  summaries: ConversationSummary[]
  activeConversationId?: string | null
  closable?: boolean
}>(), { activeConversationId: null, closable: false })

const emit = defineEmits<{ (event: 'new'): void; (event: 'select', id: string): void; (event: 'close'): void }>()
const searchQuery = ref('')

function dayBucket(value: string): '今天' | '昨天' | '更早' {
  const date = new Date(value)
  const now = new Date()
  const today = new Date(now.getFullYear(), now.getMonth(), now.getDate()).getTime()
  const item = new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime()
  if (item === today) return '今天'
  if (item === today - 86400000) return '昨天'
  return '更早'
}

function timeLabel(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '刚刚' : date.toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })
}

const filteredSummaries = computed(() => {
  const needle = searchQuery.value.toLocaleLowerCase('zh-CN')
  return props.summaries.filter(item => !needle || item.title.toLocaleLowerCase('zh-CN').includes(needle))
})
const groups = computed(() => ['今天', '昨天', '更早'].map(label => ({
  label,
  items: filteredSummaries.value.filter(item => dayBucket(item.updatedAt) === label),
})).filter(group => group.items.length))
</script>

<style scoped>
.conversation-sidebar { background: var(--app-color-surface); border-right: 1px solid var(--app-color-border); display: flex; flex-direction: column; height: 100%; min-width: 0; padding: var(--app-space-4); width: 264px; }
.conversation-sidebar__header { align-items: center; display: flex; justify-content: space-between; margin-bottom: var(--app-space-4); }
.conversation-sidebar__header > div { display: grid; gap: var(--app-space-1); }
.conversation-sidebar__header strong { color: var(--app-color-text-primary); font-size: var(--app-type-h3-size); }
.conversation-sidebar__header span { color: var(--app-color-text-muted); font-size: var(--app-type-caption-size); }
.conversation-sidebar__new { width: 100%; }
.conversation-sidebar__search { align-items: center; background: var(--v2-color-bg-surface-secondary); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-tertiary); display: flex; gap: var(--v2-space-2); margin-top: var(--v2-space-2); min-height: var(--v2-control-md); padding: 0 var(--v2-space-3); }
.conversation-sidebar__search input { background: transparent; border: 0; color: var(--v2-color-text-primary); font: var(--v2-type-body); min-width: 0; outline: 0; width: 100%; }
.conversation-sidebar__search:focus-within { border-color: var(--v2-color-brand-primary); box-shadow: var(--app-focus-ring); }
.conversation-sidebar__groups { display: grid; gap: var(--app-space-6); margin-top: var(--app-space-4); min-height: 0; overflow-y: auto; }
.conversation-group { display: grid; gap: var(--app-space-1); }
.conversation-group h2 { color: var(--app-color-text-muted); font-size: var(--app-type-caption-size); font-weight: 600; margin: 0; padding: 0 var(--app-space-2) var(--app-space-1); }
.conversation-item { align-items: center; background: transparent; border: 1px solid transparent; border-radius: var(--app-radius-2); color: var(--app-color-text-secondary); display: flex; gap: var(--app-space-2); justify-content: space-between; min-height: 48px; padding: var(--app-space-2) var(--app-space-3); text-align: left; width: 100%; }
.conversation-item:hover { background: var(--app-color-surface-muted); }
.conversation-item:focus-visible { outline: 3px solid var(--app-color-focus-ring); outline-offset: 2px; }
.conversation-item--active { background: var(--app-color-primary-subtle); border-color: var(--app-color-primary-border); color: var(--app-color-primary); }
.conversation-item__text { display: grid; gap: var(--app-space-1); min-width: 0; }
.conversation-item__text strong { color: inherit; font-size: var(--app-type-label-size); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.conversation-item__text small { color: var(--app-color-text-muted); font-size: var(--app-type-caption-size); }
.conversation-sidebar__empty { color: var(--app-color-text-muted); font-size: var(--app-type-body-size); padding: var(--app-space-4) var(--app-space-2); }
.sr-only { height: 1px; margin: -1px; overflow: hidden; position: absolute; width: 1px; clip: rect(0, 0, 0, 0); }
</style>
