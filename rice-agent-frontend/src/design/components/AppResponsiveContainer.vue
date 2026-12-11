<template>
  <div class="app-responsive-container" :class="`app-responsive-container--${width}`"><slot /></div>
</template>

<script setup lang="ts">
withDefaults(defineProps<{ width?: 'reading' | 'standard' | 'wide' | 'fluid' }>(), { width: 'wide' })
</script>

<style scoped>
.app-responsive-container { margin: 0 auto; min-width: 0; width: 100%; }
.app-responsive-container--reading { max-width: var(--v2-content-reading); }
.app-responsive-container--standard { max-width: var(--v2-content-standard); }
.app-responsive-container--wide { max-width: var(--v2-content-wide); }
.app-responsive-container--fluid { max-width: none; }
</style>
