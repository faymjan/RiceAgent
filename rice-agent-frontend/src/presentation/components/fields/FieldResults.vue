<template><section class="field-results" aria-labelledby="field-results-title"><header><div><h2 id="field-results-title">当前田块成果</h2><p>只展示当前授权田块内真实、匹配且可读的成果。</p></div><div class="field-results__actions"><AppButton size="small" variant="secondary" @click="emit('ask-ai')">与 AI 协作</AppButton><AppButton size="small" variant="secondary" @click="emit('retry')">刷新</AppButton></div></header><AppAlert v-if="error" tone="error" title="成果暂时无法加载"><span role="alert">{{ error }}</span></AppAlert><AppEmptyState v-if="!results.length" title="还没有可读成果" description="可在智能助手中继续分析当前田块。"><template #icon><FileSearch :size="23" /></template><template #actions><AppButton @click="emit('ask-ai')">打开智能助手</AppButton></template></AppEmptyState><ResultList v-else :results="results" @view="emit('view', $event)" /></section></template>
<script setup lang="ts">
import { FileSearch } from '@lucide/vue'; import { AppAlert, AppButton, AppEmptyState } from '@/design'; import type { ResultPresentation } from '@/domain/result'; import ResultList from '@/presentation/components/results/ResultList.vue'
defineProps<{ results: ResultPresentation[]; error?: string }>(); const emit = defineEmits<{ (event: 'view', resultId: string): void; (event: 'ask-ai'): void; (event: 'retry'): void }>()
</script>
<style scoped>
.field-results { display: grid; gap: var(--v2-space-4); }
.field-results > header { align-items: flex-start; display: flex; gap: var(--v2-space-4); justify-content: space-between; }
.field-results__actions { display: flex; flex-wrap: wrap; gap: var(--v2-space-2); }
.field-results h2 { font: var(--v2-type-section-heading); margin: 0; }
.field-results p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: var(--v2-space-1) 0 0; }
@media (max-width: 767px) {
  .field-results > header { flex-direction: column; }
}
</style>
