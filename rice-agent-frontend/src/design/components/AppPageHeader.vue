<template>
  <header class="app-page-header" :class="`app-page-header--${variant}`">
    <div class="app-page-header__copy">
      <h1>{{ title }}</h1>
      <p v-if="description">{{ description }}</p>
      <slot />
    </div>
    <div v-if="$slots.status" class="app-page-header__status"><slot name="status" /></div>
    <div v-if="$slots.actions" class="app-page-header__actions"><slot name="actions" /></div>
  </header>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  title: string
  description?: string
  variant?: 'default' | 'compact' | 'admin' | 'entity'
}>(), { description: '', variant: 'default' })
</script>

<style scoped>
.app-page-header { align-items: flex-start; display: flex; font-family: var(--v2-font-family-sans); gap: var(--v2-space-6); justify-content: space-between; }
.app-page-header__copy { display: grid; gap: var(--app-space-2); min-width: 0; }
.app-page-header h1 { color: var(--v2-color-text-primary); font: var(--v2-type-page-title); letter-spacing: -.032em; margin: 0; }
.app-page-header p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; max-width: 72ch; }
.app-page-header__status { align-items: center; display: flex; flex: 0 0 auto; }
.app-page-header__actions { align-items: center; display: flex; flex-wrap: wrap; gap: var(--app-space-2); }
.app-page-header--compact h1, .app-page-header--admin h1 { font-size: var(--v2-type-section-title-size); line-height: var(--v2-type-section-title-line-height); }
.app-page-header--admin { gap: var(--v2-space-4); }
.app-page-header--entity { background: linear-gradient(135deg, var(--v2-color-entity-surface), color-mix(in srgb, var(--v2-color-entity-surface) 58%, var(--v2-color-bg-canvas))); border: var(--v2-border-subtle); border-left: 4px solid var(--v2-color-brand-active); border-radius: var(--v2-radius-surface); padding: var(--v2-space-5) var(--v2-space-6); }
@media (max-width: 767px) { .app-page-header { flex-wrap: wrap; gap: var(--v2-space-3); } .app-page-header__status { order: 2; } .app-page-header__actions { flex-basis: 100%; order: 3; } }
</style>
