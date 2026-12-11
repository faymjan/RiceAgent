<template>
  <li class="evidence-item" tabindex="0">
    <BookOpenCheck :size="19" aria-hidden="true" />
    <div class="evidence-item__body">
      <div class="evidence-item__heading">
        <strong>{{ presentAssistantText(item.sourceTitle) }}</strong>
        <AppStatus :state="item.capability === 'PAGE_LEVEL' ? 'data' : 'neutral'">{{ provenanceLabel }}</AppStatus>
      </div>
      <p v-if="item.sectionPath" class="evidence-item__section">{{ presentAssistantText(item.sectionPath) }}</p>
      <p v-if="item.excerpt">{{ presentAssistantText(item.excerpt) }}</p>
      <a v-if="documentHref" :href="documentHref" target="_blank" rel="noopener noreferrer" :aria-label="`打开来源：${item.sourceTitle}`">
        打开来源文档 <ExternalLink :size="15" aria-hidden="true" />
      </a>
    </div>
  </li>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { BookOpenCheck, ExternalLink } from '@lucide/vue'
import { AppStatus } from '@/design'
import { API_BASE_URL } from '@/api/client'
import { presentAssistantText } from '@/adapters/assistantText'
import type { EvidenceForUser } from '@/domain/evidence'

const props = defineProps<{ item: EvidenceForUser }>()
const provenanceLabel = computed(() => {
  if (props.item.capability !== 'PAGE_LEVEL' || props.item.trustedPageStart === null) return '来源级引用，无可信页码'
  const end = props.item.trustedPageEnd !== null && props.item.trustedPageEnd !== props.item.trustedPageStart ? `–${props.item.trustedPageEnd}` : ''
  return `第 ${props.item.trustedPageStart}${end} 页`
})
const documentHref = computed(() => props.item.documentAccessReference ? `${API_BASE_URL}${props.item.documentAccessReference}` : null)
</script>

<style scoped>
.evidence-item { display: flex; gap: var(--v2-space-3); padding-block: var(--v2-space-4); }
.evidence-item + .evidence-item { border-top: var(--v2-divider); }
.evidence-item > svg { color: var(--v2-color-brand-primary); flex: 0 0 auto; margin-top: var(--v2-space-1); }
.evidence-item__body { display: grid; gap: var(--v2-space-2); min-width: 0; }
.evidence-item__heading { align-items: center; display: flex; flex-wrap: wrap; gap: var(--v2-space-2); }
.evidence-item strong { overflow-wrap: anywhere; }
.evidence-item p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.evidence-item__section { color: var(--v2-color-text-tertiary) !important; font: var(--v2-type-caption) !important; }
.evidence-item a { align-items: center; color: var(--v2-color-brand-active); display: inline-flex; font: var(--v2-type-label); gap: var(--v2-space-1); justify-self: start; text-decoration: none; }
.evidence-item a:hover { text-decoration: underline; }
.evidence-item:focus-visible, .evidence-item a:focus-visible { outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
</style>
