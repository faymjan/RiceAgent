<template>
  <li class="asset-row">
    <span class="asset-row__icon" aria-hidden="true"><Satellite :size="20" /></span>
    <div class="asset-row__identity">
      <strong>{{ asset.name }}</strong>
      <span>{{ asset.modality }} · {{ formattedDate }}</span>
    </div>
    <span class="asset-row__scope">{{ asset.scopeLabel }}</span>
    <div class="asset-row__readiness">
      <AppStatus :state="tone">{{ asset.statusLabel }}</AppStatus>
      <small v-if="asset.blocker">{{ asset.blocker }}</small>
    </div>
    <AppButton size="small" variant="secondary" :aria-label="`查看 ${asset.name} 详情`" @click="$emit('select', asset)">查看详情</AppButton>
  </li>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Satellite } from '@lucide/vue'
import { AppButton, AppStatus } from '@/design'
import type { AssetPresentation } from '@/domain/asset'

const props = defineProps<{ asset: AssetPresentation }>()
defineEmits<{ (event: 'select', asset: AssetPresentation): void }>()
const formattedDate = computed(() => props.asset.captureDate ? new Date(props.asset.captureDate).toLocaleDateString('zh-CN') : '采集日期未登记')
const tone = computed(() => ({
  ready: 'success', working: 'primary', complete: 'success', needs_attention: 'warning', unavailable: 'warning', failed: 'error',
} as const)[props.asset.status])
</script>

<style scoped>
.asset-row { align-items: center; border-bottom: var(--v2-divider); display: grid; gap: var(--v2-space-4); grid-template-columns: auto minmax(180px, 1.2fr) minmax(180px, 1fr) minmax(190px, 1fr) auto; padding: var(--v2-space-4) 0; }
.asset-row__icon { align-items: center; background: var(--v2-color-bg-surface-secondary); border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: inline-flex; height: var(--v2-control-md); justify-content: center; width: var(--v2-control-md); }
.asset-row__identity, .asset-row__readiness { display: grid; gap: var(--v2-space-1); min-width: 0; }
.asset-row__identity strong { font: var(--v2-type-label); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.asset-row__identity span, .asset-row__scope, .asset-row__readiness small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.asset-row__scope { color: var(--v2-color-text-secondary); }
.asset-row__readiness small { color: var(--v2-color-text-secondary); line-height: var(--v2-type-caption-line-height); }

/* The desktop shell still includes the primary rail at 1024px.  Collapse the
   metadata row before its fixed-width columns can make the field workspace
   wider than the available content canvas. */
@media (max-width: 1279px) {
  .asset-row { grid-template-columns: auto minmax(0, 1fr) auto; }
  .asset-row__scope, .asset-row__readiness { grid-column: 2 / -1; }
}

@media (max-width: 767px) {
  .asset-row { align-items: start; grid-template-columns: auto minmax(0, 1fr); }
  .asset-row__identity strong { overflow-wrap: anywhere; text-overflow: clip; white-space: normal; }
  .asset-row__scope, .asset-row__readiness, .asset-row :deep(.app-button) { grid-column: 1 / -1; }
  .asset-row :deep(.app-button) { width: 100%; }
}
</style>
