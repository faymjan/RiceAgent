<template>
  <button
    class="app-icon-button"
    :class="[`app-icon-button--${variant}`, `app-icon-button--${size}`]"
    :type="type"
    :aria-label="label"
    :title="title || label"
    :disabled="disabled"
  >
    <span aria-hidden="true"><slot /></span>
  </button>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  label: string
  title?: string
  variant?: 'default' | 'ghost' | 'danger'
  size?: 'small' | 'default' | 'large'
  type?: 'button' | 'submit' | 'reset'
  disabled?: boolean
}>(), {
  title: undefined,
  variant: 'default',
  size: 'default',
  type: 'button',
  disabled: false,
})
</script>

<style scoped>
.app-icon-button {
  align-items: center;
  background: var(--app-color-surface);
  border: 1px solid var(--app-color-border);
  border-radius: var(--app-radius-2);
  color: var(--app-color-text-secondary);
  display: inline-flex;
  justify-content: center;
  padding: 0;
  transition: background-color var(--app-motion-fast), border-color var(--app-motion-fast), color var(--app-motion-fast);
}
.app-icon-button--small { height: var(--v2-control-sm); width: var(--v2-control-sm); }
.app-icon-button--default { height: var(--v2-control-md); width: var(--v2-control-md); }
.app-icon-button--large { height: var(--v2-control-lg); width: var(--v2-control-lg); }
.app-icon-button--ghost { background: transparent; border-color: transparent; }
.app-icon-button--danger { color: var(--app-color-error); }
.app-icon-button:hover:not(:disabled) { background: var(--app-color-surface-muted); color: var(--app-color-text-primary); }
.app-icon-button--danger:hover:not(:disabled) { background: var(--app-color-error-subtle); color: var(--app-color-error); }
.app-icon-button:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-icon-button:disabled { cursor: not-allowed; opacity: .56; }
.app-icon-button > span { align-items: center; display: inline-flex; justify-content: center; }
</style>
