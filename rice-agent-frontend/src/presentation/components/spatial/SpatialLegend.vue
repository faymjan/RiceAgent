<template>
  <section class="spatial-legend" aria-labelledby="spatial-legend-title">
    <header><div><span>可信图例</span><h3 id="spatial-legend-title">等级与剂量</h3></div><AppStatus state="success">已验证</AppStatus></header>
    <ul>
      <li v-for="(entry, index) in legend.entries" :key="`${entry.label}-${entry.value}`">
        <span class="spatial-legend__swatch" :style="{ backgroundColor: swatchColor(entry, index) }" aria-hidden="true" />
        <span>{{ entry.label }}</span>
        <strong>{{ displayValue(entry) }}</strong>
      </li>
    </ul>
    <p>文字、数值与单位来自已验证元数据；颜色只负责视觉映射，不用于反推科学值。</p>
  </section>
</template>
<script setup lang="ts">
import { AppStatus } from '@/design'
import type { SpatialLegend, SpatialLegendEntry } from '@/domain/spatial'
const props = defineProps<{ legend: SpatialLegend }>()
function displayValue(entry: SpatialLegendEntry) {
  if (entry.value === null || entry.value === undefined) return '类别'
  const value = typeof entry.value === 'number' ? Number(entry.value.toFixed(3)).toString() : entry.value
  return `${value}${entry.unit || props.legend.unit ? ` ${entry.unit || props.legend.unit}` : ''}`
}
function swatchColor(entry: SpatialLegendEntry, index: number) {
  if (entry.semanticRole === 'unclassified_output') return 'var(--v2-color-map-unclassified)'
  const zoneIndex = props.legend.entries.slice(0, index).filter(item => item.semanticRole === 'prescription_zone').length
  return zoneIndex <= 0 ? 'var(--v2-color-map-low)' : zoneIndex === 1 ? 'var(--v2-color-map-mid)' : 'var(--v2-color-map-high)'
}
</script>
<style scoped>
.spatial-legend { display: grid; gap: var(--v2-space-4); }
.spatial-legend header { align-items: center; display: flex; justify-content: space-between; }
.spatial-legend header > div { display: grid; gap: var(--v2-space-1); }
.spatial-legend header span { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.spatial-legend h3 { font: var(--v2-type-label); margin: 0; }
.spatial-legend ul { display: grid; list-style: none; margin: 0; padding: 0; }
.spatial-legend li { align-items: center; border-top: var(--v2-divider); display: grid; gap: var(--v2-space-3); grid-template-columns: 18px minmax(0, 1fr) auto; padding-block: var(--v2-space-3); }
.spatial-legend__swatch { border: var(--v2-divider); border-radius: var(--v2-radius-small); display: block; height: 16px; width: 16px; }
.spatial-legend li > span:not(.spatial-legend__swatch) { color: var(--v2-color-text-secondary); font: var(--v2-type-body); }
.spatial-legend strong { font: var(--v2-type-label); }
.spatial-legend p { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); margin: 0; }
</style>
