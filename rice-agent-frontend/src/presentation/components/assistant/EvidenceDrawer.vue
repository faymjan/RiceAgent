<template>
  <AppDrawer :open="open" title="回答依据" @close="emit('close')">
    <div class="evidence-drawer">
      <p class="evidence-drawer__intro">以下内容用于说明回答依据。只有来源提供了可靠页码时才显示页码。</p>
      <EvidenceList v-if="evidence.length" :evidence="evidence" />
      <article v-for="(item, index) in webEvidence" :key="`${item.url}-${index}`" class="evidence-item evidence-item--web">
        <header><Globe2 :size="18" aria-hidden="true" /><a :href="item.url" target="_blank" rel="noopener noreferrer">{{ presentAssistantText(item.title) }}</a></header>
        <AppStatus state="data">公开网络资料 · 仅作参考</AppStatus>
        <p>{{ presentAssistantText(item.snippet) }}</p>
      </article>
      <AppEmptyState v-if="!evidence.length && !webEvidence.length" title="本次回答没有返回可展示依据" description="你可以补充问题或切换到更完整的田块上下文后重试。" />
      <AppButton v-if="evidence.length" variant="secondary" @click="emit('open-knowledge')">查找相关资料</AppButton>
    </div>
  </AppDrawer>
</template>

<script setup lang="ts">
import { Globe2 } from '@lucide/vue'
import { AppButton, AppDrawer, AppEmptyState, AppStatus } from '@/design'
import type { EvidenceForUser } from '@/domain/evidence'
import type { WebEvidenceResult } from '@/types/api'
import { presentAssistantText } from '@/adapters/assistantText'
import EvidenceList from '@/presentation/components/evidence/EvidenceList.vue'

withDefaults(defineProps<{ open: boolean; evidence?: EvidenceForUser[]; webEvidence?: WebEvidenceResult[] }>(), { evidence: () => [], webEvidence: () => [] })
const emit = defineEmits<{ (event: 'close'): void; (event: 'open-knowledge'): void }>()
</script>

<style scoped>
.evidence-drawer { display: grid; gap: var(--app-space-4); }
.evidence-drawer__intro { color: var(--app-color-text-secondary); line-height: var(--app-type-body-line-height); margin: 0; }
.evidence-item { border-left: 3px solid var(--app-color-evidence); display: grid; gap: var(--app-space-2); padding: var(--app-space-2) var(--app-space-4); }
.evidence-item header { align-items: center; color: var(--app-color-text-primary); display: flex; gap: var(--app-space-2); }
.evidence-item header > svg { color: var(--app-color-evidence); flex: 0 0 auto; }
.evidence-item p { color: var(--app-color-text-secondary); line-height: var(--app-type-body-line-height); margin: 0; }
.evidence-item a { color: var(--app-color-data); font-weight: 600; }
.evidence-item a:focus-visible { outline: 3px solid var(--app-color-focus-ring); outline-offset: 2px; }
.evidence-item--web { background: var(--app-color-data-subtle); border-radius: 0 var(--app-radius-2) var(--app-radius-2) 0; }
</style>
