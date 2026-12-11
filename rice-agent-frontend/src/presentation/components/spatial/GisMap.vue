<template>
  <section class="gis-map" role="region" aria-label="RGB 追肥处方空间结果地图">
    <div ref="target" class="gis-map__viewport" tabindex="0" />
    <div class="gis-map__controls" aria-label="地图控制">
      <AppIconButton label="放大地图" @click="zoomBy(1)"><ZoomIn :size="18" /></AppIconButton>
      <AppIconButton label="缩小地图" @click="zoomBy(-1)"><ZoomOut :size="18" /></AppIconButton>
      <AppIconButton label="适合成果范围" @click="fitResult"><Focus :size="18" /></AppIconButton>
    </div>
    <label class="gis-map__layer-toggle"><input v-model="layerVisible" type="checkbox" />显示处方图层</label>
    <p v-if="phase !== 'ready'" class="gis-map__status" :class="`gis-map__status--${phase}`" role="status" aria-live="polite">{{ statusText }}</p>
  </section>
</template>
<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { Focus, ZoomIn, ZoomOut } from '@lucide/vue'
import { AppIconButton } from '@/design'
import { toBackendSpatialUrl } from '@/api/algorithms'
import type { RenderableSpatialArtifact } from '@/domain/spatial'
import { createAuthorizedCogLoader, createCogLoadAudit, type AuthorizedCogLoadAudit } from '@/presentation/services/authorizedCogLoader'

const props = defineProps<{ artifact: RenderableSpatialArtifact }>()
const emit = defineEmits<{ (event: 'load-error'): void; (event: 'audit', audit: AuthorizedCogLoadAudit): void }>()
const target = ref<HTMLElement | null>(null)
const phase = ref<'loading' | 'ready' | 'error'>('loading')
const layerVisible = ref(true)
const statusText = computed(() => phase.value === 'loading' ? '正在分段加载处方图层…' : phase.value === 'ready' ? '处方图层已加载，可使用缩放与适合范围控件查看。' : '地图加载未完成，已清除空间图层。')
let map: { getView(): { getZoom(): number | undefined; setZoom(value: number): void; fit(extent: number[], options: Record<string, unknown>): void }; setTarget(target?: HTMLElement): void; dispose(): void; updateSize(): void } | null = null
let layer: { setVisible(value: boolean): void; setSource(source: null): void } | null = null
let source: { getState(): string; on(type: string, listener: () => void): void; un(type: string, listener: () => void): void; dispose(): void } | null = null
let controller: AbortController | null = null
let audit = createCogLoadAudit()
let epoch = 0

function paletteStyle(artifact: RenderableSpatialArtifact) {
  const entries = artifact.legend?.entries || []
  const styles = getComputedStyle(document.documentElement)
  const zones = entries.filter(entry => entry.semanticRole === 'prescription_zone')
  const expression: unknown[] = ['case']
  for (const entry of entries) {
    if (typeof entry.value !== 'number') continue
    const zoneIndex = zones.indexOf(entry)
    const token = entry.semanticRole === 'unclassified_output'
      ? '--v2-color-map-unclassified'
      : zoneIndex <= 0 ? '--v2-color-map-low' : zoneIndex === 1 ? '--v2-color-map-mid' : '--v2-color-map-high'
    expression.push(['==', ['band', 1], entry.value], styles.getPropertyValue(token).trim())
  }
  expression.push('transparent')
  return { color: expression }
}

function fitResult() {
  if (!map) return
  const { minX, minY, maxX, maxY } = props.artifact.extent
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  map.getView().fit([minX, minY, maxX, maxY], { padding: [32, 32, 32, 32], duration: reduced ? 0 : 180, maxZoom: 19 })
}

function zoomBy(delta: number) {
  if (!map) return
  const view = map.getView()
  view.setZoom((view.getZoom() || 0) + delta)
}

function cleanup() {
  epoch += 1
  controller?.abort()
  controller = null
  if (source) {
    source.un('change', onSourceChange)
    source.un('error', fail)
  }
  layer?.setSource(null)
  source?.dispose()
  map?.setTarget(undefined)
  map?.dispose()
  emit('audit', { ...audit })
  source = null
  layer = null
  map = null
}

function fail() {
  if (phase.value === 'error') return
  phase.value = 'error'
  controller?.abort()
  layer?.setSource(null)
  emit('load-error')
}

function onSourceChange() {
  if (source?.getState() === 'ready') phase.value = 'ready'
  else if (source?.getState() === 'error') fail()
}

async function initialize() {
  cleanup()
  const currentEpoch = ++epoch
  phase.value = 'loading'
  layerVisible.value = true
  audit = createCogLoadAudit()
  controller = new AbortController()
  await nextTick()
  if (!target.value || controller.signal.aborted) return
  try {
    const [{ default: OlMap }, { default: View }, { default: WebGLTileLayer }, { default: GeoTIFFSource }, { defaults: defaultControls }] = await Promise.all([
      import('ol/Map.js'), import('ol/View.js'), import('ol/layer/WebGLTile.js'), import('ol/source/GeoTIFF.js'), import('ol/control/defaults.js'),
    ])
    if (currentEpoch !== epoch || !target.value || controller.signal.aborted) return
    const authorizedUrl = toBackendSpatialUrl(props.artifact.renderUrl)
    const loader = createAuthorizedCogLoader(authorizedUrl, controller.signal, audit)
    const nextSource = new GeoTIFFSource({
      sources: [{ url: authorizedUrl, loader, bands: [1], ...(props.artifact.nodata === null || props.artifact.nodata === undefined ? {} : { nodata: props.artifact.nodata }) }],
      normalize: false,
      interpolate: false,
      projection: props.artifact.sourceCrs,
      sourceOptions: { credentials: 'include', maxRanges: 0, allowFullFile: false },
      transition: 0,
    })
    const nextLayer = new WebGLTileLayer({ source: nextSource, style: paletteStyle(props.artifact) })
    const { minX, minY, maxX, maxY } = props.artifact.extent
    const nextMap = new OlMap({
      target: target.value,
      controls: defaultControls({ zoom: false, rotate: false, attribution: false }),
      layers: [nextLayer],
      view: new View({ projection: props.artifact.displayCrs, center: [(minX + maxX) / 2, (minY + maxY) / 2], extent: [minX, minY, maxX, maxY], zoom: 15 }),
    })
    source = nextSource
    layer = nextLayer
    map = nextMap
    source.on('change', onSourceChange)
    source.on('error', fail)
    fitResult()
    map.updateSize()
  } catch {
    if (currentEpoch === epoch) fail()
  }
}

watch(() => props.artifact.immutableIdentity, () => { void initialize() }, { immediate: true })
watch(layerVisible, visible => layer?.setVisible(visible))
onBeforeUnmount(cleanup)
</script>
<style scoped>
.gis-map { background: var(--v2-color-bg-surface-secondary); min-height: clamp(520px, 66vh, 680px); overflow: hidden; position: relative; }
.gis-map__viewport { height: 100%; min-height: clamp(520px, 66vh, 680px); outline: none; width: 100%; }
.gis-map__viewport:focus-visible { outline: var(--app-focus-outline); outline-offset: calc(var(--v2-focus-offset) * -1); }
.gis-map__controls { display: grid; gap: var(--v2-space-2); left: var(--v2-space-3); position: absolute; top: var(--v2-space-3); }
.gis-map__controls :deep(.app-icon-button) { background: var(--v2-color-bg-surface); }
.gis-map__layer-toggle { align-items: center; background: var(--v2-color-bg-surface); bottom: var(--v2-space-3); display: flex; font: var(--v2-type-label); gap: var(--v2-space-2); left: var(--v2-space-3); padding: var(--v2-space-2) var(--v2-space-3); position: absolute; }
.gis-map__layer-toggle input { accent-color: var(--v2-color-brand-primary); }
.gis-map__status { background: color-mix(in srgb, var(--v2-color-bg-surface) 92%, transparent); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); font: var(--v2-type-caption); margin: 0; max-width: min(60%, 360px); padding: var(--v2-space-2) var(--v2-space-3); position: absolute; right: var(--v2-space-3); top: var(--v2-space-3); }
.gis-map__status--error { background: var(--v2-color-state-danger-soft); color: var(--v2-color-state-danger); }
@media (max-width: 1279px) and (min-width: 768px) { .gis-map, .gis-map__viewport { min-height: clamp(480px, 62vh, 600px); } }
@media (max-width: 767px) { .gis-map, .gis-map__viewport { min-height: clamp(320px, 55vh, 360px); }.gis-map__status { bottom: auto; left: auto; max-width: calc(100% - var(--v2-space-6)); right: var(--v2-space-3); top: var(--v2-space-3); } }
</style>
