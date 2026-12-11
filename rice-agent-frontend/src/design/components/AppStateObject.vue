<template>
  <section class="app-state-object" :class="`app-state-object--${state}`" :role="role" :aria-live="live">
    <span class="app-state-object__icon" aria-hidden="true"><component :is="icon" :size="20" /></span>
    <div class="app-state-object__copy"><h2>{{ title }}</h2><p v-if="description">{{ description }}</p></div>
    <div v-if="$slots.actions" class="app-state-object__actions"><slot name="actions" /></div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { AlertTriangle, CircleOff, CloudOff, FileWarning, LoaderCircle } from '@lucide/vue'

const props = withDefaults(defineProps<{
  state: 'loading' | 'empty' | 'error' | 'unauthorized' | 'degraded'
  title: string
  description?: string
}>(), { description: '' })

const icon = computed(() => ({ loading: LoaderCircle, empty: CircleOff, error: AlertTriangle, unauthorized: FileWarning, degraded: CloudOff })[props.state])
const role = computed(() => props.state === 'error' ? 'alert' : 'status')
const live = computed(() => props.state === 'error' ? 'assertive' : 'polite')
</script>

<style scoped>
.app-state-object { align-items: flex-start; background: var(--v2-color-section-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); color: var(--v2-color-text-secondary); display: flex; gap: var(--v2-space-3); padding: var(--v2-space-5); }
.app-state-object__icon { align-items: center; background: var(--v2-color-bg-surface-secondary); border-radius: var(--v2-radius-control); color: var(--v2-color-text-tertiary); display: inline-flex; flex: 0 0 var(--v2-control-md); height: var(--v2-control-md); justify-content: center; }
.app-state-object__copy { display: grid; gap: var(--v2-space-1); min-width: 0; }
.app-state-object h2 { color: var(--v2-color-text-primary); font: var(--v2-type-section-title); margin: 0; }
.app-state-object p { font: var(--v2-type-body); margin: 0; max-width: 64ch; }
.app-state-object__actions { align-items: center; display: flex; flex: 0 0 auto; gap: var(--v2-space-2); }
.app-state-object--loading .app-state-object__icon { color: var(--v2-color-ai-accent); }
.app-state-object--error { background: var(--v2-color-state-danger-soft); border-color: var(--v2-color-state-danger); }
.app-state-object--error .app-state-object__icon { background: var(--v2-color-state-danger-soft); color: var(--v2-color-state-danger); }
.app-state-object--unauthorized { background: var(--v2-color-bg-surface-secondary); }
.app-state-object--degraded { background: var(--v2-color-state-warning-soft); border-color: var(--v2-color-state-warning); }
.app-state-object--degraded .app-state-object__icon { background: var(--v2-color-state-warning-soft); color: var(--v2-color-state-warning); }
@media (max-width: 767px) { .app-state-object { padding: var(--v2-space-4); } .app-state-object__actions { align-self: stretch; flex-basis: 100%; margin-top: var(--v2-space-1); } }
</style>
