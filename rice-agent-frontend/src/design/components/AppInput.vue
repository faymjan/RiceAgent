<template>
  <label class="app-field" :for="inputId">
    <span v-if="label" class="app-field__label">{{ label }}<span v-if="required" aria-hidden="true"> *</span></span>
    <span class="app-input-wrap" :class="{ 'app-input-wrap--error': Boolean(error) }">
      <span v-if="$slots.leading" class="app-input-wrap__icon" aria-hidden="true"><slot name="leading" /></span>
      <input
        :id="inputId"
        class="app-input"
        :value="modelValue"
        :type="type"
        :name="name"
        :placeholder="placeholder"
        :autocomplete="autocomplete"
        :disabled="disabled"
        :readonly="readonly"
        :required="required"
        :aria-invalid="error ? 'true' : undefined"
        :aria-describedby="describedBy"
        @input="emitValue"
        @blur="$emit('blur', $event)"
      />
      <span v-if="$slots.trailing" class="app-input-wrap__icon" aria-hidden="true"><slot name="trailing" /></span>
    </span>
    <span v-if="error" :id="errorId" class="app-field__message app-field__message--error">{{ error }}</span>
    <span v-else-if="hint" :id="hintId" class="app-field__message">{{ hint }}</span>
  </label>
</template>

<script setup lang="ts">
import { computed, getCurrentInstance } from 'vue'

const props = withDefaults(defineProps<{
  modelValue?: string | number
  id?: string
  label?: string
  type?: string
  name?: string
  placeholder?: string
  autocomplete?: string
  hint?: string
  error?: string
  disabled?: boolean
  readonly?: boolean
  required?: boolean
}>(), {
  modelValue: '',
  id: undefined,
  label: '',
  type: 'text',
  name: undefined,
  placeholder: '',
  autocomplete: undefined,
  hint: '',
  error: '',
  disabled: false,
  readonly: false,
  required: false,
})

const emit = defineEmits<{
  (event: 'update:modelValue', value: string): void
  (event: 'blur', value: FocusEvent): void
}>()

const uid = getCurrentInstance()?.uid ?? 0
const inputId = computed(() => props.id || `app-input-${uid}`)
const hintId = computed(() => `${inputId.value}-hint`)
const errorId = computed(() => `${inputId.value}-error`)
const describedBy = computed(() => props.error ? errorId.value : props.hint ? hintId.value : undefined)

function emitValue(event: Event) {
  emit('update:modelValue', (event.target as HTMLInputElement).value)
}
</script>

<style scoped>
.app-field { color: var(--app-color-text-primary); display: grid; font-family: var(--app-font-family); gap: var(--app-space-2); }
.app-field__label { font-size: var(--app-type-label-size); font-weight: var(--app-type-label-weight); line-height: var(--app-type-label-line-height); }
.app-input-wrap { align-items: center; background: var(--app-color-surface); border: 1px solid var(--app-color-border-strong); border-radius: var(--app-radius-2); display: flex; min-height: var(--v2-control-md); transition: border-color var(--app-motion-fast), box-shadow var(--app-motion-fast); }
.app-input-wrap:focus-within { border-color: var(--app-color-primary); box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-input-wrap--error { border-color: var(--app-color-error); }
.app-input-wrap--error:focus-within { border-color: var(--app-color-error); }
.app-input { background: transparent; border: 0; color: var(--app-color-text-primary); flex: 1; font: var(--app-type-body-weight) var(--app-type-body-size)/var(--app-type-body-line-height) var(--app-font-family); height: calc(var(--v2-control-md) - 2px); min-width: 0; outline: 0; padding: 0 var(--app-space-3); }
.app-input::placeholder { color: var(--app-color-text-muted); }
.app-input:disabled { cursor: not-allowed; }
.app-input-wrap:has(.app-input:disabled) { background: var(--app-color-surface-muted); opacity: .68; }
.app-input-wrap__icon { color: var(--app-color-text-muted); display: inline-flex; padding-inline: var(--app-space-3); }
.app-field__message { color: var(--app-color-text-muted); font-size: var(--app-type-caption-size); line-height: var(--app-type-caption-line-height); }
.app-field__message--error { color: var(--app-color-error); }
</style>
