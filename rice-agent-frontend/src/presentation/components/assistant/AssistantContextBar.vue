<template>
  <header class="context-bar">
    <AppButton class="context-bar__history" variant="ghost" size="small" aria-label="打开对话记录" @click="emit('open-conversations')">
      <template #leading><History :size="17" /></template>
      对话记录
    </AppButton>
    <button
      type="button"
      class="context-bar__summary"
      aria-label="打开当前上下文"
      :aria-expanded="contextOpen"
      @click="emit('open-context')"
    >
      <MapPinned :size="17" aria-hidden="true" />
      <span class="context-bar__scope"><strong>{{ contextTitle }}</strong><small>{{ seasonTitle }}</small></span>
      <span v-if="statusItems.length" class="context-bar__statuses" aria-label="当前状态">
        <span v-for="item in statusItems" :key="item" class="context-bar__status">{{ item }}</span>
      </span>
      <PanelRightOpen :size="17" aria-hidden="true" />
    </button>
  </header>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { History, MapPinned, PanelRightOpen } from '@lucide/vue'
import { AppButton } from '@/design'
import { mapAssetStatus } from '@/adapters/asset'
import { useContextStore } from '@/stores/context'
import { useWorkspaceStore } from '@/stores/workspace'

defineProps<{ contextOpen: boolean }>()
const emit = defineEmits<{ (event: 'open-conversations'): void; (event: 'open-context'): void }>()
const contextStore = useContextStore()
const workspaceStore = useWorkspaceStore()

const contextTitle = computed(() => contextStore.currentField?.field_name || '通用咨询')
const seasonTitle = computed(() => contextStore.currentSeason?.season_name || '未选择生产季')
const statusItems = computed(() => {
  if (!contextStore.currentField) return []
  const items: string[] = []
  const rgbReady = workspaceStore.assets.some(asset => /rgb/i.test(`${asset.sensor_type} ${asset.asset_kind} ${asset.asset_name}`) && mapAssetStatus(asset).status === 'ready')
  const m3mPending = workspaceStore.assets.some(asset => /m3m|multi|多光谱/i.test(`${asset.sensor_type} ${asset.asset_kind} ${asset.asset_name}`) && /BAND_MAPPING_UNRESOLVED|波段/i.test(`${asset.eligibility_reason} ${asset.status}`))
  if (rgbReady) items.push('RGB 可用')
  if (workspaceStore.existingResults.length) items.push(`已有成果 ${workspaceStore.existingResults.length}`)
  if (m3mPending) items.push('M3M 待确认')
  return items.slice(0, 3)
})
</script>

<style scoped>
.context-bar { align-items: center; background: color-mix(in srgb, var(--v2-color-bg-surface) 94%, transparent); border-bottom: var(--v2-divider); display: flex; gap: var(--v2-space-2); min-height: var(--v2-control-lg); padding: var(--v2-space-2) var(--v2-space-5); }
.context-bar__history { display: none; }
.context-bar__summary { align-items: center; background: transparent; border: 0; border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: flex; gap: var(--v2-space-2); margin-left: auto; min-height: var(--v2-control-md); min-width: 0; padding: 0 var(--v2-space-2); text-align: left; }
.context-bar__summary:hover { background: var(--v2-color-bg-surface-secondary); }
.context-bar__summary:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.context-bar__scope { display: grid; min-width: 0; }
.context-bar__scope strong { color: var(--v2-color-text-primary); font: var(--v2-type-label); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.context-bar__scope small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.context-bar__statuses { display: flex; gap: var(--v2-space-1); }
.context-bar__status { background: var(--v2-color-brand-pale); border-radius: var(--v2-radius-pill); color: var(--v2-color-brand-active); font: var(--v2-type-caption); padding: var(--v2-space-1) var(--v2-space-2); white-space: nowrap; }

@media (max-width: 1023px) {
  .context-bar__history { display: inline-flex; }
}

@media (max-width: 767px) {
  .context-bar { padding: var(--v2-space-2) var(--v2-space-3); }
  .context-bar__history :deep(.app-button__label) { display: none; }
  .context-bar__summary { flex: 1; margin-left: 0; }
  .context-bar__statuses { display: none; }
  .context-bar__scope { flex: 1; }
}
</style>
