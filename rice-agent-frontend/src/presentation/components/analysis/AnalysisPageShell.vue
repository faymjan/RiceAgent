<template>
  <div class="analysis-page-shell" :class="{ 'analysis-page-shell--wide': wide }">
    <div class="analysis-page-shell__navigation"><AnalysisSectionNav /><AppButton class="analysis-page-shell__context-trigger" size="small" variant="secondary" @click="openForViewport"><template #leading><PanelRightOpen :size="16" /></template>分析上下文</AppButton></div>
    <slot name="header" />
    <slot />
    <AppDrawer :open="compactOpen" title="分析上下文" side="right" @close="compactOpen = false"><AnalysisContextPanel /></AppDrawer>
  </div>
</template>

<script setup lang="ts">
import { PanelRightOpen } from '@lucide/vue'
import { AppButton, AppDrawer } from '@/design'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'
import AnalysisSectionNav from './AnalysisSectionNav.vue'
import AnalysisContextPanel from './AnalysisContextPanel.vue'
withDefaults(defineProps<{ wide?: boolean }>(), { wide: false })
const { compactOpen, openForViewport } = useContextPanelState()
</script>

<style scoped>
.analysis-page-shell { box-sizing: border-box; display: grid; gap: var(--v2-space-6); margin: 0 auto; max-width: var(--v2-content-standard); min-height: 100dvh; padding: var(--v2-space-8); }
.analysis-page-shell--wide { max-width: none; width: 100%; }
.analysis-page-shell__navigation { align-items: center; background: var(--v2-color-navigation-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); box-shadow: inset 4px 0 0 var(--v2-color-data-strong); display: grid; gap: var(--v2-space-3); grid-template-columns: minmax(0, 1fr) auto; padding: var(--v2-space-2); }
.analysis-page-shell__context-trigger { display: none; }
@media (max-width: 1023px) { .analysis-page-shell__context-trigger { display: inline-flex; } }
@media (max-width: 767px) { .analysis-page-shell { gap: var(--v2-space-4); padding: var(--v2-space-4) var(--v2-space-3); }.analysis-page-shell__navigation { align-items: stretch; gap: var(--v2-space-2); grid-template-columns: 1fr; }.analysis-page-shell__context-trigger { justify-self: start; order: -1; } }
</style>
