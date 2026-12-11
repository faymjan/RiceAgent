<template>
  <article class="app-selected-object" :aria-current="current ? 'true' : undefined"><slot /></article>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ current?: boolean }>(), { current: true })
</script>

<style scoped>
.app-selected-object { background: var(--v2-color-selected-surface); border: 1px solid var(--v2-color-brand-primary); border-radius: var(--v2-radius-surface); box-shadow: inset 3px 0 0 var(--v2-color-brand-active); min-width: 0; }
</style>
