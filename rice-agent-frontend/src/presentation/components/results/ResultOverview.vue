<template>
  <section class="result-overview" aria-label="算法结果">
    <div class="result-overview__content">
      <CultivationResultRenderer v-if="result.kind === 'cultivation'" :result="result" />
      <PhenologyResultRenderer v-else-if="result.kind === 'phenology'" :result="result" />
      <PrescriptionResultRenderer v-else-if="result.kind === 'fertilizer'" :result="result" :spatial="spatial" :spatial-loading="spatialLoading" />
      <section v-else class="result-overview__generic" aria-labelledby="generic-result-title"><span>可信算法结果</span><h2 id="generic-result-title">{{ result.title }}</h2><p>{{ result.summary }}</p></section>
      <ResultProvenanceBoundary />
      <ResultNextActions :kind="result.kind" :field-available="Boolean(result.fieldId)" @ask-assistant="emit('ask-assistant')" @open-field="emit('open-field')" />
    </div>
  </section>
</template>
<script setup lang="ts">
import type { ResultPresentation } from '@/domain/result'
import type { SpatialWorkspacePresentation } from '@/domain/spatial'
import CultivationResultRenderer from './CultivationResultRenderer.vue'
import PhenologyResultRenderer from './PhenologyResultRenderer.vue'
import PrescriptionResultRenderer from './PrescriptionResultRenderer.vue'
import ResultProvenanceBoundary from './ResultProvenanceBoundary.vue'
import ResultNextActions from './ResultNextActions.vue'
withDefaults(defineProps<{ result: ResultPresentation; spatial?: SpatialWorkspacePresentation | null; spatialLoading?: boolean }>(), { spatial: null, spatialLoading: false })
const emit = defineEmits<{ (event: 'ask-assistant'): void; (event: 'open-field'): void }>()
</script>
<style scoped>
.result-overview, .result-overview__content { display: grid; gap: var(--app-space-6); }
.result-overview__generic { display: grid; gap: var(--app-space-2); }
.result-overview__generic > span { color: var(--app-color-success); font-size: var(--app-type-label-size); font-weight: 650; }
.result-overview__generic h2 { font-size: var(--app-type-h2-size); margin: 0; }
.result-overview__generic p { color: var(--app-color-text-secondary); line-height: var(--app-type-body-large-line-height); margin: 0; }
</style>
