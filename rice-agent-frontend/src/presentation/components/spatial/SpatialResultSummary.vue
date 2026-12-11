<template>
  <section class="spatial-result-summary" aria-label="处方核心摘要">
    <p>{{ result.summary }}</p>
    <dl v-if="primaryMetrics.length">
      <div v-for="metric in primaryMetrics" :key="metric.label"><dt>{{ metric.label }}</dt><dd>{{ metric.value }}</dd></div>
    </dl>
  </section>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import type { ResultPresentation } from '@/domain/result'
const props = defineProps<{ result: ResultPresentation }>()
const primaryMetrics = computed(() => {
  const average = props.result.metrics.find(item => item.label === '平均施用量')
  const range = props.result.metrics.find(item => item.label === '执行范围')
  return [average, range].filter((item): item is NonNullable<typeof item> => Boolean(item))
})
</script>
<style scoped>
.spatial-result-summary { align-items: end; display: grid; gap: var(--v2-space-4); grid-template-columns: minmax(220px, 1fr) auto; }
.spatial-result-summary p { color: var(--v2-color-text-secondary); font: var(--v2-type-body-large); margin: 0; }
.spatial-result-summary dl { display: flex; flex-wrap: wrap; gap: var(--v2-space-8); margin: 0; }
.spatial-result-summary dl > div { display: grid; gap: var(--v2-space-1); min-width: 176px; }
.spatial-result-summary dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.spatial-result-summary dd { font: var(--v2-type-body-large); font-weight: 600; margin: 0; }
@media (max-width: 767px) { .spatial-result-summary { align-items: start; grid-template-columns: 1fr; }.spatial-result-summary > p:first-child { display: none; }.spatial-result-summary dl { display: grid; gap: var(--v2-space-3); grid-template-columns: 1fr 1fr; }.spatial-result-summary dl > div { min-width: 0; } }
</style>
