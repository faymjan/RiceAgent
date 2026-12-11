<template>
  <span class="app-badge" :class="`app-badge--${tone}`"><slot /></span>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  tone?: 'neutral' | 'primary' | 'ai' | 'success' | 'data' | 'warning' | 'error'
}>(), { tone: 'neutral' })
</script>

<style scoped>
.app-badge {
  align-items: center;
  background: var(--app-color-surface-muted);
  border: 1px solid var(--app-color-border);
  border-radius: var(--app-radius-pill);
  color: var(--app-color-text-secondary);
  display: inline-flex;
  font: var(--app-type-label-weight) var(--app-type-caption-size)/var(--app-type-caption-line-height) var(--app-font-family);
  min-height: 24px;
  padding: 0 var(--app-space-2);
}
.app-badge--primary { background: var(--app-color-primary-subtle); border-color: var(--app-color-primary-border); color: var(--app-color-primary); }
.app-badge--ai { background: var(--app-color-ai-subtle); border-color: var(--app-color-ai-border); color: var(--app-color-ai-text); }
.app-badge--success { background: var(--app-color-success-subtle); border-color: var(--app-color-success-border); color: var(--app-color-success); }
.app-badge--data { background: var(--app-color-data-subtle); border-color: var(--app-color-data-border); color: var(--app-color-data); }
.app-badge--warning { background: var(--app-color-warning-subtle); border-color: var(--app-color-warning-border); color: var(--app-color-warning); }
.app-badge--error { background: var(--app-color-error-subtle); border-color: var(--app-color-error-border); color: var(--app-color-error); }
</style>
