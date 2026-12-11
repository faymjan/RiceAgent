<template>
  <button
    class="app-button"
    :class="[`app-button--${variant}`, `app-button--${size}`]"
    :type="type"
    :disabled="disabled || loading"
    :aria-busy="loading || undefined"
  >
    <span v-if="$slots.leading" class="app-button__icon" aria-hidden="true"><slot name="leading" /></span>
    <span class="app-button__label"><slot /></span>
    <span v-if="$slots.trailing" class="app-button__icon" aria-hidden="true"><slot name="trailing" /></span>
  </button>
</template>

<script setup lang="ts">
withDefaults(defineProps<{
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  size?: 'small' | 'default' | 'large'
  type?: 'button' | 'submit' | 'reset'
  disabled?: boolean
  loading?: boolean
}>(), {
  variant: 'primary',
  size: 'default',
  type: 'button',
  disabled: false,
  loading: false,
})
</script>

<style scoped>
.app-button {
  align-items: center;
  border: 1px solid transparent;
  border-radius: var(--app-radius-2);
  display: inline-flex;
  font: var(--app-type-label-weight) var(--app-type-label-size)/var(--app-type-label-line-height) var(--app-font-family);
  gap: var(--app-space-2);
  justify-content: center;
  padding: 0 var(--app-space-4);
  transition: background-color var(--app-motion-fast), border-color var(--app-motion-fast), color var(--app-motion-fast), box-shadow var(--app-motion-fast);
}
.app-button--small { height: var(--v2-control-sm); padding-inline: var(--app-space-3); }
.app-button--default { height: var(--v2-control-md); }
.app-button--large { height: var(--v2-control-lg); padding-inline: var(--app-space-6); }
.app-button--primary { background: var(--app-color-primary); color: var(--app-color-text-on-brand); }
.app-button--primary:hover:not(:disabled) { background: var(--app-color-primary-hover); }
.app-button--primary:active:not(:disabled) { background: var(--app-color-primary-active); }
.app-button--secondary { background: var(--app-color-surface); border-color: var(--app-color-border-strong); color: var(--app-color-text-primary); }
.app-button--secondary:hover:not(:disabled), .app-button--ghost:hover:not(:disabled) { background: var(--app-color-surface-muted); }
.app-button--ghost { background: transparent; color: var(--app-color-text-secondary); }
.app-button--danger { background: var(--app-color-error); color: var(--app-color-text-inverse); }
.app-button--danger:hover:not(:disabled) { background: var(--app-color-error-strong); }
.app-button:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-button:disabled { background: var(--app-color-surface-muted); border-color: var(--app-color-border); color: var(--app-color-text-muted); cursor: not-allowed; opacity: 1; }
.app-button__icon { display: inline-flex; flex: 0 0 auto; }
</style>
