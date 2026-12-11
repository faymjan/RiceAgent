<template>
  <span
    class="app-skeleton"
    :class="{ 'app-skeleton--circle': circle }"
    :style="style"
    aria-hidden="true"
  />
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  width?: string
  height?: string
  circle?: boolean
}>(), { width: '100%', height: '16px', circle: false })

const style = computed(() => ({ width: props.width, height: props.height }))
</script>

<style scoped>
.app-skeleton { animation: app-skeleton-pulse var(--app-motion-slow) ease-in-out infinite alternate; background: var(--app-color-surface-muted); border-radius: var(--app-radius-1); display: inline-block; max-width: 100%; }
.app-skeleton--circle { border-radius: var(--app-radius-pill); }
@keyframes app-skeleton-pulse { from { opacity: .62; } to { opacity: 1; } }
@media (prefers-reduced-motion: reduce) { .app-skeleton { animation: none; } }
</style>
