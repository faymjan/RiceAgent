<template>
  <section class="app-empty-state" role="status">
    <div v-if="$slots.icon" class="app-empty-state__icon" aria-hidden="true"><slot name="icon" /></div>
    <h2>{{ title }}</h2>
    <p v-if="description">{{ description }}</p>
    <div v-if="$slots.actions" class="app-empty-state__actions"><slot name="actions" /></div>
  </section>
</template>

<script setup lang="ts">
defineProps<{ title: string; description?: string }>()
</script>

<style scoped>
.app-empty-state { align-items: center; color: var(--app-color-text-secondary); display: flex; flex-direction: column; font-family: var(--app-font-family); gap: var(--app-space-3); justify-content: center; padding: var(--app-space-12) var(--app-space-6); text-align: center; }
.app-empty-state__icon { align-items: center; background: var(--app-color-primary-subtle); border-radius: var(--app-radius-pill); color: var(--app-color-primary); display: inline-flex; height: 48px; justify-content: center; width: 48px; }
.app-empty-state h2 { color: var(--app-color-text-primary); font-size: var(--app-type-h3-size); font-weight: var(--app-type-h3-weight); line-height: var(--app-type-h3-line-height); margin: 0; }
.app-empty-state p { font-size: var(--app-type-body-size); line-height: var(--app-type-body-line-height); margin: 0; max-width: 52ch; }
.app-empty-state__actions { align-items: center; display: flex; flex-wrap: wrap; gap: var(--app-space-2); justify-content: center; margin-top: var(--app-space-1); }
</style>
