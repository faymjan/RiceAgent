<template>
  <section class="app-alert" :class="`app-alert--${tone}`" :role="role" :aria-live="live">
    <span v-if="$slots.icon" class="app-alert__icon" aria-hidden="true"><slot name="icon" /></span>
    <div class="app-alert__content">
      <strong v-if="title">{{ title }}</strong>
      <div class="app-alert__body"><slot /></div>
    </div>
    <div v-if="$slots.actions" class="app-alert__actions"><slot name="actions" /></div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  tone?: 'info' | 'success' | 'warning' | 'error'
  title?: string
}>(), { tone: 'info', title: '' })

const role = computed(() => props.tone === 'error' ? 'alert' : 'status')
const live = computed(() => props.tone === 'error' ? 'assertive' : 'polite')
</script>

<style scoped>
.app-alert { align-items: flex-start; background: var(--app-color-data-subtle); border: 1px solid var(--app-color-data-border); border-radius: var(--app-radius-2); color: var(--app-color-text-secondary); display: flex; font-family: var(--app-font-family); gap: var(--app-space-3); padding: var(--app-space-3) var(--app-space-4); }
.app-alert--success { background: var(--app-color-success-subtle); border-color: var(--app-color-success-border); }
.app-alert--warning { background: var(--app-color-warning-subtle); border-color: var(--app-color-warning-border); }
.app-alert--error { background: var(--app-color-error-subtle); border-color: var(--app-color-error-border); }
.app-alert__icon { display: inline-flex; flex: 0 0 auto; }
.app-alert__content { display: grid; flex: 1; font-size: var(--app-type-body-size); gap: var(--app-space-1); line-height: var(--app-type-body-line-height); min-width: 0; }
.app-alert__content strong { color: var(--app-color-text-primary); font-size: var(--app-type-label-size); }
.app-alert__actions { align-items: center; display: flex; flex: 0 0 auto; }
</style>
