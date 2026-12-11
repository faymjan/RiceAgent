<template>
  <section class="spatial-workspace" aria-label="空间处方结果工作区">
    <SpatialResultSummary :result="result" />
    <div v-if="loading" class="spatial-workspace__loading" role="status" aria-live="polite"><span><LoaderCircle :size="18" aria-hidden="true" />正在核验空间文件与渲染条件…</span></div>
    <GisCanvas v-else-if="spatial?.artifact && !runtimeFallback" :artifact="spatial.artifact" @load-error="onLoadError" @audit="emit('audit', $event)" />
    <SpatialResultFallback v-else-if="effectiveFallback" :fallback="effectiveFallback" @open-files="emit('open-files')" />
    <AppAlert v-if="result.warnings.length" tone="warning" title="结果提示"><ul><li v-for="warning in result.warnings" :key="warning">{{ warning }}</li></ul></AppAlert>
  </section>
</template>
<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { LoaderCircle } from '@lucide/vue'
import { AppAlert } from '@/design'
import { mapSpatialTransportFailure } from '@/adapters/spatial'
import type { ResultPresentation } from '@/domain/result'
import type { SpatialFallbackPresentation, SpatialWorkspacePresentation } from '@/domain/spatial'
import type { AuthorizedCogLoadAudit } from '@/presentation/services/authorizedCogLoader'
import GisCanvas from './GisCanvas.vue'
import SpatialResultFallback from './SpatialResultFallback.vue'
import SpatialResultSummary from './SpatialResultSummary.vue'
const props = defineProps<{ result: ResultPresentation; spatial: SpatialWorkspacePresentation | null; loading: boolean }>()
const emit = defineEmits<{ (event: 'open-files'): void; (event: 'audit', audit: AuthorizedCogLoadAudit): void }>()
const runtimeFallback = ref<SpatialFallbackPresentation | null>(null)
const effectiveFallback = computed(() => runtimeFallback.value || props.spatial?.fallback || null)
function onLoadError() { runtimeFallback.value = mapSpatialTransportFailure(props.result.artifacts.some(item => item.downloadable)) }
watch(() => props.spatial?.artifact?.immutableIdentity, () => { runtimeFallback.value = null })
</script>
<style scoped>
.spatial-workspace { display: grid; gap: var(--v2-space-4); }
.spatial-workspace__loading { align-items: flex-start; background: var(--v2-color-bg-surface-secondary); display: flex; min-height: clamp(520px, 66vh, 680px); padding: var(--v2-space-3); }
.spatial-workspace__loading span { align-items: center; background: var(--v2-color-bg-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: inline-flex; font: var(--v2-type-caption); gap: var(--v2-space-2); padding: var(--v2-space-2) var(--v2-space-3); }
.spatial-workspace__loading svg { animation: spatial-spin 900ms linear infinite; }
.spatial-workspace ul { margin: 0; padding-left: var(--v2-space-5); }
@keyframes spatial-spin { to { transform: rotate(360deg); } }
@media (prefers-reduced-motion: reduce) { .spatial-workspace__loading svg { animation: none; } }
@media (max-width: 767px) { .spatial-workspace { gap: var(--v2-space-3); }.spatial-workspace__loading { min-height: clamp(320px, 55vh, 360px); } }
</style>
