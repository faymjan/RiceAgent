<template>
  <section class="app-page-layout" :class="[`app-page-layout--${surface}`, `app-page-layout--${width}`]">
    <header v-if="$slots.header" class="app-page-layout__header"><slot name="header" /></header>
    <div class="app-page-layout__content"><slot /></div>
  </section>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  surface?: 'neutral' | 'attention' | 'error' | 'data'
  width?: 'reading' | 'standard' | 'wide' | 'fluid'
}>(), { surface: 'neutral', width: 'wide' })
</script>

<style scoped>
.app-page-layout { box-sizing: border-box; margin: 0 auto; min-height: 100%; padding: var(--v2-space-8); width: 100%; }
.app-page-layout--reading { max-width: var(--v2-content-reading); }
.app-page-layout--standard { max-width: var(--v2-content-standard); }
.app-page-layout--wide { max-width: var(--v2-content-wide); }
.app-page-layout--fluid { max-width: none; }
.app-page-layout--attention, .app-page-layout--error, .app-page-layout--data { background: transparent; }
.app-page-layout__header { margin-bottom: var(--app-space-6); }
.app-page-layout__content { min-width: 0; }
@media (max-width: 767px) { .app-page-layout { padding: var(--v2-space-5) var(--v2-space-4); } }
</style>
