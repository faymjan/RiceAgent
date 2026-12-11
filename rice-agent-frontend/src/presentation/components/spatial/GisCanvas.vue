<template>
  <section class="gis-canvas" aria-label="GIS 成果画布">
    <GisMap :artifact="artifact" @load-error="emit('load-error')" @audit="emit('audit', $event)" />
    <details class="gis-canvas__compact-details">
      <summary>查看处方详情</summary>
      <div><SpatialLegend v-if="artifact.legend" :legend="artifact.legend" /><dl><div><dt>图层</dt><dd>真实 RGB 追肥处方</dd></div><div><dt>空间参考</dt><dd>已验证地理坐标</dd></div><div><dt>范围</dt><dd>使用成果登记范围</dd></div><div><dt>加载方式</dt><dd>授权分段读取</dd></div></dl></div>
    </details>
  </section>
</template>
<script setup lang="ts">
import type { RenderableSpatialArtifact } from '@/domain/spatial'
import type { AuthorizedCogLoadAudit } from '@/presentation/services/authorizedCogLoader'
import GisMap from './GisMap.vue'
import SpatialLegend from './SpatialLegend.vue'
defineProps<{ artifact: RenderableSpatialArtifact }>()
const emit = defineEmits<{ (event: 'load-error'): void; (event: 'audit', audit: AuthorizedCogLoadAudit): void }>()
</script>
<style scoped>
.gis-canvas { border-block: var(--v2-divider); display: grid; min-width: 0; }
.gis-canvas__compact-details { display: none; }
.gis-canvas__compact-details > div { background: var(--v2-color-bg-surface); border-top: var(--v2-divider); display: grid; gap: var(--v2-space-6); padding: var(--v2-space-5); }
.gis-canvas__compact-details summary { color: var(--v2-color-brand-active); cursor: pointer; font: var(--v2-type-label); list-style-position: inside; padding: var(--v2-space-4); }
.gis-canvas dl { border-top: var(--v2-divider); display: grid; gap: var(--v2-space-3); margin: 0; padding-top: var(--v2-space-4); }
.gis-canvas dl > div { display: grid; gap: var(--v2-space-1); }
.gis-canvas dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.gis-canvas dd { font: var(--v2-type-body); margin: 0; }
@media (max-width: 1023px) { .gis-canvas__compact-details { display: block; } }
</style>
