<template>
  <span class="app-status" :class="`app-status--${state}`" role="status">
    <span class="app-status__mark" aria-hidden="true"><component :is="mark" :size="12" :stroke-width="2.2" /></span>
    <span><slot /></span>
  </span>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Check, Circle, Diamond, TriangleAlert, X } from '@lucide/vue'

const props = withDefaults(defineProps<{
  state?: 'neutral' | 'primary' | 'success' | 'data' | 'ai' | 'field' | 'warning' | 'error'
}>(), { state: 'neutral' })

const mark = computed(() => ({
  neutral: Circle,
  primary: Diamond,
  success: Check,
  data: Diamond,
  ai: Diamond,
  field: Check,
  warning: TriangleAlert,
  error: X,
})[props.state])
</script>

<style scoped>
.app-status {
  align-items: center;
  color: var(--app-color-text-secondary);
  display: inline-flex;
  font: var(--app-type-label-weight) var(--app-type-label-size)/var(--app-type-label-line-height) var(--app-font-family);
  gap: var(--app-space-2);
}
.app-status__mark { align-items: center; background: var(--app-color-surface-muted); border-radius: var(--app-radius-pill); display: inline-flex; height: 20px; justify-content: center; width: 20px; }
.app-status--primary { color: var(--app-color-primary); }
.app-status--primary .app-status__mark { background: var(--app-color-primary-subtle); }
.app-status--success { color: var(--app-color-success); }
.app-status--success .app-status__mark { background: var(--app-color-success-subtle); }
.app-status--data { color: var(--app-color-data); }
.app-status--data .app-status__mark { background: var(--app-color-data-subtle); }
.app-status--ai { color: var(--v2-color-ai-accent); }
.app-status--ai .app-status__mark { background: var(--v2-color-ai-soft); }
.app-status--field { color: var(--v2-color-field-strong); }
.app-status--field .app-status__mark { background: var(--v2-color-field-soft); }
.app-status--warning { color: var(--app-color-warning); }
.app-status--warning .app-status__mark { background: var(--app-color-warning-subtle); }
.app-status--error { color: var(--app-color-error); }
.app-status--error .app-status__mark { background: var(--app-color-error-subtle); }
</style>
