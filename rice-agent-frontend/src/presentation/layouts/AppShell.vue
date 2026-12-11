<template>
  <div class="app-shell" :data-product-area="productArea">
    <GlobalSidebar :drawer-open="tabletNavigationOpen" @close-drawer="tabletNavigationOpen = false" />
    <button v-if="tabletNavigationOpen" type="button" class="app-shell__navigation-scrim" aria-label="关闭全局导航" @click="tabletNavigationOpen = false" />
    <div class="app-shell__workspace">
      <main id="primary-workspace" class="app-shell__primary" tabindex="-1">
        <header class="app-shell__top-context" :aria-label="`${workspaceLabel}页面导航`">
          <AppIconButton
            class="app-shell__navigation-trigger"
            variant="ghost"
            label="打开全局导航"
            :aria-expanded="tabletNavigationOpen"
            @click="tabletNavigationOpen = true"
          >
            <Menu :size="20" aria-hidden="true" />
          </AppIconButton>
          <div class="app-shell__top-context-copy">
            <strong>{{ workspaceLabel }}</strong>
          </div>
          <button
            v-if="contextActionAvailable"
            type="button"
            class="app-shell__context-action"
            :aria-label="contextActionLabel"
            @click="openForViewport"
          >
            <SlidersHorizontal v-if="productArea === 'workbench'" :size="18" aria-hidden="true" />
            <Sparkles v-else :size="18" aria-hidden="true" />
            <span>{{ contextActionLabel }}</span>
          </button>
          <span v-else class="app-shell__context-action-spacer" aria-hidden="true" />
        </header>
        <div class="app-shell__page"><RouterView /></div>
      </main>
      <AppSidecarShell v-if="contextSlotEnabled" class="app-shell__context">
        <RouterView name="context" />
      </AppSidecarShell>
    </div>
  </div>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { RouterView, useRoute } from 'vue-router'
import { Menu, SlidersHorizontal, Sparkles } from '@lucide/vue'
import { AppIconButton, AppSidecarShell } from '@/design'
import GlobalSidebar from '@/presentation/navigation/GlobalSidebar.vue'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'

const route = useRoute()
const { desktopExpanded, openForViewport } = useContextPanelState()
const tabletNavigationOpen = ref(false)
const contextRailAvailable = ref(false)
const productArea = computed(() => String(route.meta.productArea || 'system'))
const contextSlotEnabled = computed(() => route.meta.contextPanel === 'persistent' && contextRailAvailable.value && desktopExpanded.value)
const workspaceLabel = computed(() => ({
  workbench: '智能助手',
  production: '我的农田',
  data: '我的农田',
  analysis: '任务与成果',
  professional: '专业工具',
  knowledge: '知识库',
  system: '系统管理',
}[productArea.value] || 'Rice Agent'))
const contextActionAvailable = computed(() => ['workbench', 'production', 'data', 'analysis', 'professional'].includes(productArea.value))
const contextActionLabel = computed(() => productArea.value === 'workbench' ? '上下文' : '问智能助手')
let contextRailMedia: MediaQueryList | null = null
const CONTEXT_RAIL_MIN_WIDTH = 1600

function syncContextRail(event: MediaQueryList | MediaQueryListEvent) {
  contextRailAvailable.value = event.matches
}

watch(() => route.fullPath, () => { tabletNavigationOpen.value = false })

function closeNavigationOnEscape(event: KeyboardEvent) {
  if (event.key === 'Escape' && tabletNavigationOpen.value) tabletNavigationOpen.value = false
}

onMounted(() => {
  contextRailMedia = window.matchMedia(`(min-width: ${CONTEXT_RAIL_MIN_WIDTH}px)`)
  syncContextRail(contextRailMedia)
  contextRailMedia.addEventListener('change', syncContextRail)
  window.addEventListener('keydown', closeNavigationOnEscape)
})

onUnmounted(() => {
  contextRailMedia?.removeEventListener('change', syncContextRail)
  window.removeEventListener('keydown', closeNavigationOnEscape)
})
</script>

<style scoped>
.app-shell { --v2-color-bg-canvas: var(--v2-color-workspace-business); background: var(--v2-color-bg-canvas); display: flex; min-height: 100dvh; }
.app-shell[data-product-area='workbench'] {
  --v2-color-bg-canvas: var(--v2-color-workspace-assistant);
  --app-type-h2-size: var(--v2-type-section-title-size);
  --app-type-h2-weight: var(--v2-type-section-title-weight);
  --app-type-h2-line-height: var(--v2-type-section-title-line-height);
  --app-type-h3-size: var(--v2-type-section-title-size);
  --app-type-h3-weight: var(--v2-type-section-title-weight);
  --app-type-h3-line-height: var(--v2-type-section-title-line-height);
}
.app-shell__workspace { display: flex; flex: 1; min-width: 0; }
.app-shell:not([data-product-area='workbench']) .app-shell__workspace { background: var(--v2-color-navigation-surface-strong); gap: 1px; }
.app-shell__primary { background: var(--v2-color-bg-canvas); flex: 1; min-width: 0; outline: 0; }
.app-shell:not([data-product-area='workbench']) .app-shell__primary { box-shadow: inset 1px 0 0 color-mix(in srgb, var(--v2-color-border-strong) 68%, transparent); }
.app-shell__primary:focus-visible { box-shadow: inset var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: calc(var(--v2-focus-offset) * -1); }
.app-shell__top-context { align-items: center; backdrop-filter: blur(16px); background: color-mix(in srgb, var(--v2-color-bg-canvas) 90%, white); border-bottom: var(--v2-divider); display: flex; height: var(--v2-top-context-height); justify-content: space-between; padding: 0 var(--v2-space-6); position: sticky; top: 0; z-index: var(--v2-z-sticky); }
.app-shell:not([data-product-area='workbench']) .app-shell__top-context { background: color-mix(in srgb, var(--v2-color-navigation-surface) 94%, white); border-bottom: 1px solid var(--v2-color-border-strong); box-shadow: 0 1px 0 color-mix(in srgb, var(--v2-color-border-subtle) 48%, transparent); }
.app-shell__top-context-copy { align-items: center; display: flex; min-width: 0; }
.app-shell__top-context-copy strong { color: var(--v2-color-text-primary); font: var(--v2-type-label); }
.app-shell:not([data-product-area='workbench']) .app-shell__top-context-copy strong { align-items: center; display: inline-flex; gap: var(--v2-space-2); }
.app-shell:not([data-product-area='workbench']) .app-shell__top-context-copy strong::before { background: var(--v2-color-brand-active); border-radius: var(--v2-radius-pill); content: ''; height: 7px; width: 7px; }
.app-shell__context-action { align-items: center; background: var(--v2-color-bg-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: inline-flex; font: var(--v2-type-label); gap: var(--v2-space-2); min-height: var(--v2-control-md); padding: 0 var(--v2-space-3); }
.app-shell__context-action:hover { background: var(--v2-color-bg-surface-secondary); color: var(--v2-color-text-primary); }
.app-shell__context-action:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-shell__context-action-spacer { width: var(--v2-control-md); }
.app-shell__page { min-height: calc(100dvh - var(--v2-top-context-height)); }
.app-shell__context { flex: 0 0 var(--v2-context-panel-large); overflow: auto; width: var(--v2-context-panel-large); }
.app-shell__navigation-trigger, .app-shell__navigation-scrim { display: none; }
.app-shell[data-product-area='workbench'] :deep(.app-sidecar-shell) { background: var(--v2-color-section-surface); border-left: var(--v2-divider); box-shadow: none; }
.app-shell[data-product-area='workbench'] :deep(.app-tabs) { background: transparent; border: 0; border-bottom: 1px solid var(--app-color-border); border-radius: 0; box-shadow: none; padding: 0; }
.app-shell[data-product-area='workbench'] :deep(.app-tabs__tab--selected) { background: var(--app-color-primary-subtle); color: var(--app-color-primary); }

/* 1024 keeps the compact persistent sidebar; drawer composition begins at 768 and below. */
@media (max-width: 768px) {
  .app-shell__navigation-trigger { display: inline-flex; }
  .app-shell__navigation-scrim { background: var(--v2-color-overlay); border: 0; display: block; inset: 0; position: fixed; z-index: calc(var(--v2-z-navigation) - 1); }
  .app-shell__top-context { display: grid; gap: var(--v2-space-3); grid-template-columns: var(--v2-control-md) minmax(0, 1fr) var(--v2-control-md); padding: 0 var(--v2-space-4); }
  .app-shell__top-context-copy { justify-content: center; text-align: center; }
  .app-shell__context-action { background: transparent; border-color: transparent; border-radius: 0; justify-self: end; min-width: var(--v2-touch-target-min); padding: 0; width: var(--v2-touch-target-min); }
  .app-shell__context-action span { display: none; }
  .app-shell[data-product-area='workbench'] :deep(.context-bar) { display: none; }
}

@media (max-width: 768px) {
  .app-shell { display: block; }
  .app-shell__workspace { min-height: 100dvh; padding-bottom: var(--v2-content-safe-bottom); }
  .app-shell__primary { width: 100%; }
  .app-shell__top-context { height: var(--v2-top-context-height); padding: 0 var(--v2-space-4); }
  .app-shell__page { min-height: calc(100dvh - var(--v2-top-context-height) - var(--v2-content-safe-bottom)); }
}
</style>

<style scoped>
.app-shell[data-product-area='professional'] .app-shell__primary { background:var(--v2-material-canvas); }
.app-shell[data-product-area='professional'] .app-shell__top-context { background:var(--v2-material-glass); backdrop-filter:blur(18px); border-bottom:1px solid #c9dddd; box-shadow:0 1px 0 #ffffffa6; }
.app-shell[data-product-area='professional'] .app-shell__context-action { background:#ffffff94; border-color:#d5e5e5; color:#446970; box-shadow:0 1px 0 white inset; }
@media(max-width:768px){
  .app-shell[data-product-area='professional'] .app-shell__workspace { padding-bottom:calc(var(--v2-mobile-bottom-nav-height) + env(safe-area-inset-bottom, 0px) + 20px); }
}
</style>
