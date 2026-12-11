<template>
  <section class="result-artifact-boundary" aria-labelledby="result-artifact-boundary-title">
    <FileArchive :size="22" aria-hidden="true" />
    <div>
      <h2 id="result-artifact-boundary-title">成果文件</h2>
      <p>当前成果没有已核验的可下载交付件。文件可用性会在正式交付能力接入并完成授权核验后单独显示。</p>
    </div>
    <AppStatus state="warning">暂不可下载</AppStatus>
  </section>
</template>

<script setup lang="ts">
import { FileArchive } from '@lucide/vue'
import { AppStatus } from '@/design'
</script>

<style scoped>
.result-artifact-boundary { align-items: start; background: var(--v2-color-bg-surface-secondary); display: grid; gap: var(--v2-space-3); grid-template-columns: auto minmax(0, 1fr) auto; padding: var(--v2-space-5); }
.result-artifact-boundary > svg { color: var(--v2-color-state-warning); }
.result-artifact-boundary > div { display: grid; gap: var(--v2-space-1); }
.result-artifact-boundary h2 { font: var(--v2-type-section-title); margin: 0; }
.result-artifact-boundary p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
@media (max-width: 767px) { .result-artifact-boundary { grid-template-columns: auto minmax(0, 1fr); }.result-artifact-boundary :deep(.app-status) { grid-column: 2; justify-self: start; } }
</style>
