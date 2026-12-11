<template>
  <section class="app-section" :class="`app-section--${tone}`">
    <slot />
  </section>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ tone?: 'default' | 'subtle' }>(), { tone: 'default' })
</script>

<style scoped>
.app-section { background: var(--v2-color-section-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); min-width: 0; }
.app-section--subtle { background: var(--v2-color-bg-surface-secondary); }
</style>
