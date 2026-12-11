<template>
  <component
    :is="isInteractive ? 'button' : 'section'"
    class="app-card"
    :class="[`app-card--${variant}`, { 'app-card--interactive': isInteractive }]"
    :type="isInteractive ? 'button' : undefined"
  >
    <slot />
  </component>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  variant?: 'surface' | 'interactive' | 'result' | 'attention'
  interactive?: boolean
}>(), {
  variant: 'surface',
  interactive: false,
})

const isInteractive = computed(() => props.interactive || props.variant === 'interactive')
</script>

<style scoped>
.app-card {
  background: var(--app-color-surface);
  border: 1px solid var(--app-color-border);
  border-radius: var(--app-radius-3);
  box-shadow: var(--app-shadow-0);
  color: var(--app-color-text-primary);
  display: block;
  font-family: var(--app-font-family);
  padding: var(--app-space-6);
  text-align: left;
  width: 100%;
}
.app-card--interactive { cursor: pointer; transition: border-color var(--app-motion-fast), box-shadow var(--app-motion-fast), transform var(--app-motion-fast); }
.app-card--interactive:hover { border-color: var(--app-color-primary-border); box-shadow: var(--app-shadow-2); }
.app-card--interactive:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-card--result { border-color: var(--app-color-success-border); }
.app-card--attention { background: var(--app-color-warning-subtle); border-color: var(--app-color-warning-border); }
</style>
