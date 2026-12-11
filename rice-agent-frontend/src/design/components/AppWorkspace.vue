<template>
  <section class="app-workspace" :class="`app-workspace--${tone}`">
    <slot />
  </section>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ tone?: 'business' | 'assistant' }>(), { tone: 'business' })
</script>

<style scoped>
.app-workspace { background: var(--v2-color-workspace-business); min-height: 100%; }
.app-workspace--assistant { background: var(--v2-color-workspace-assistant); }
</style>
