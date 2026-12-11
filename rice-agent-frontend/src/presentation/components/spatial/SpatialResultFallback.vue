<template>
  <section class="spatial-fallback" role="status" aria-live="polite" aria-labelledby="spatial-fallback-title">
    <MapMinus :size="28" aria-hidden="true" />
    <div><h3 id="spatial-fallback-title">{{ fallback.title }}</h3><p>{{ fallback.message }}</p></div>
  </section>
</template>
<script setup lang="ts">
import { MapMinus } from '@lucide/vue'
import type { SpatialFallbackPresentation } from '@/domain/spatial'
defineProps<{ fallback: SpatialFallbackPresentation }>()
</script>
<style scoped>
.spatial-fallback { align-items: flex-start; background: var(--v2-color-bg-surface-secondary); display: grid; gap: var(--v2-space-4); grid-template-columns: auto minmax(0, 1fr) auto; padding: var(--v2-space-5); }
.spatial-fallback > svg { color: var(--v2-color-state-warning); }
.spatial-fallback div { display: grid; gap: var(--v2-space-1); }
.spatial-fallback h3 { font: var(--v2-type-label); margin: 0; }
.spatial-fallback p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
@media (max-width: 767px) { .spatial-fallback { grid-template-columns: auto minmax(0, 1fr); }.spatial-fallback :deep(.app-button) { grid-column: 1 / -1; justify-self: stretch; } }
</style>
