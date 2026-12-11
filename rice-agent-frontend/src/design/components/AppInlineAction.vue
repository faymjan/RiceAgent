<template>
  <button type="button" class="app-inline-action" :disabled="disabled"><slot /></button>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ disabled?: boolean }>(), { disabled: false })
</script>

<style scoped>
.app-inline-action { background: transparent; border: 0; border-radius: var(--v2-radius-small); color: var(--v2-color-brand-active); font: var(--v2-type-label); min-height: var(--v2-touch-target-min); padding: 0 var(--v2-space-2); text-decoration: none; }
.app-inline-action:hover:not(:disabled) { background: var(--v2-color-brand-pale); color: var(--v2-color-brand-active); }
.app-inline-action:disabled { color: var(--v2-color-text-tertiary); cursor: not-allowed; }
.app-inline-action:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
</style>
