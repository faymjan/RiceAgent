<template>
  <button v-if="total" type="button" class="evidence-preview" @click="emit('open')">
    <span class="evidence-preview__icon" aria-hidden="true"><BookOpenCheck :size="17" /></span>
    <span class="evidence-preview__copy">
      <strong>资料依据 · {{ total }}</strong>
      <small>{{ firstSource }}</small>
    </span>
    <span class="evidence-preview__capabilities">
      <span v-if="pageLevelCount">页级 {{ pageLevelCount }}</span>
      <span v-if="sourceOnlyCount">来源级 {{ sourceOnlyCount }}</span>
    </span>
    <ChevronRight :size="16" aria-hidden="true" />
  </button>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { BookOpenCheck, ChevronRight } from '@lucide/vue'
import { mapEvidenceForUser, type RawEvidenceForMapping } from '@/adapters/evidence'
import type { WebEvidenceResult } from '@/types/api'

const props = withDefaults(defineProps<{ evidence?: RawEvidenceForMapping[]; webEvidence?: WebEvidenceResult[] }>(), {
  evidence: () => [],
  webEvidence: () => [],
})
const emit = defineEmits<{ (event: 'open'): void }>()
const mapped = computed(() => props.evidence.map(item => mapEvidenceForUser(item)))
const total = computed(() => mapped.value.length + props.webEvidence.length)
const pageLevelCount = computed(() => mapped.value.filter(item => item.capability === 'PAGE_LEVEL').length)
const sourceOnlyCount = computed(() => mapped.value.filter(item => item.capability === 'SOURCE_LEVEL_ONLY').length + props.webEvidence.length)
const firstSource = computed(() => mapped.value[0]?.sourceTitle || props.webEvidence[0]?.source_name || '查看本次回答的来源边界')
</script>

<style scoped>
.evidence-preview { align-items: center; background: var(--v2-color-bg-surface-secondary); border: 0; border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: grid; gap: var(--v2-space-2); grid-template-columns: auto minmax(0, 1fr) auto auto; min-height: var(--v2-control-lg); padding: var(--v2-space-2) var(--v2-space-3); text-align: left; width: 100%; }
.evidence-preview:hover { background: var(--v2-color-bg-surface-hover); color: var(--v2-color-text-primary); }
.evidence-preview:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.evidence-preview__icon { align-items: center; background: var(--v2-color-brand-soft); border-radius: var(--v2-radius-pill); color: var(--v2-color-brand-active); display: inline-flex; height: var(--v2-space-8); justify-content: center; width: var(--v2-space-8); }
.evidence-preview__copy { display: grid; min-width: 0; }
.evidence-preview__copy strong { color: var(--v2-color-text-primary); font: var(--v2-type-label); }
.evidence-preview__copy small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.evidence-preview__capabilities { display: flex; gap: var(--v2-space-1); }
.evidence-preview__capabilities span { background: var(--v2-color-bg-surface); border-radius: var(--v2-radius-pill); font: var(--v2-type-caption); padding: var(--v2-space-1) var(--v2-space-2); white-space: nowrap; }
@media (max-width: 767px) { .evidence-preview__capabilities { display: none; } }
</style>
