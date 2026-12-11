<template>
  <label class="app-field" :for="selectId">
    <span v-if="label" class="app-field__label">{{ label }}<span v-if="required" aria-hidden="true"> *</span></span>
    <span class="app-select-wrap" :class="{ 'app-select-wrap--error': Boolean(error) }">
      <select
        :id="selectId"
        class="app-select"
        :value="modelValue"
        :name="name"
        :disabled="disabled"
        :required="required"
        :aria-invalid="error ? 'true' : undefined"
        :aria-describedby="describedBy"
        @change="emitValue"
      >
        <option v-if="placeholder" value="" disabled>{{ placeholder }}</option>
        <option v-for="option in options" :key="String(option.value)" :value="option.value" :disabled="option.disabled">
          {{ option.label }}
        </option>
        <slot />
      </select>
      <span class="app-select__chevron" aria-hidden="true"><ChevronDown :size="16" /></span>
    </span>
    <span v-if="error" :id="errorId" class="app-field__message app-field__message--error">{{ error }}</span>
    <span v-else-if="hint" :id="hintId" class="app-field__message">{{ hint }}</span>
  </label>
</template>

<script setup lang="ts">
import { computed, getCurrentInstance } from 'vue'
import { ChevronDown } from '@lucide/vue'

interface SelectOption {
  label: string
  value: string | number
  disabled?: boolean
}

const props = withDefaults(defineProps<{
  modelValue?: string | number
  id?: string
  label?: string
  name?: string
  placeholder?: string
  options?: SelectOption[]
  hint?: string
  error?: string
  disabled?: boolean
  required?: boolean
}>(), {
  modelValue: '',
  id: undefined,
  label: '',
  name: undefined,
  placeholder: '',
  options: () => [],
  hint: '',
  error: '',
  disabled: false,
  required: false,
})

const emit = defineEmits<{ (event: 'update:modelValue', value: string): void }>()
const uid = getCurrentInstance()?.uid ?? 0
const selectId = computed(() => props.id || `app-select-${uid}`)
const hintId = computed(() => `${selectId.value}-hint`)
const errorId = computed(() => `${selectId.value}-error`)
const describedBy = computed(() => props.error ? errorId.value : props.hint ? hintId.value : undefined)

function emitValue(event: Event) {
  emit('update:modelValue', (event.target as HTMLSelectElement).value)
}
</script>

<style scoped>
.app-field { color: var(--app-color-text-primary); display: grid; font-family: var(--app-font-family); gap: var(--app-space-2); }
.app-field__label { font-size: var(--app-type-label-size); font-weight: var(--app-type-label-weight); line-height: var(--app-type-label-line-height); }
.app-select-wrap { align-items: center; background: var(--app-color-surface); border: 1px solid var(--app-color-border-strong); border-radius: var(--app-radius-2); display: flex; min-height: var(--v2-control-md); position: relative; transition: border-color var(--app-motion-fast), box-shadow var(--app-motion-fast); }
.app-select-wrap:focus-within { border-color: var(--app-color-primary); box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.app-select-wrap--error { border-color: var(--app-color-error); }
.app-select { appearance: none; background: transparent; border: 0; color: var(--app-color-text-primary); flex: 1; font: var(--app-type-body-weight) var(--app-type-body-size)/var(--app-type-body-line-height) var(--app-font-family); height: calc(var(--v2-control-md) - 2px); outline: 0; padding: 0 var(--app-space-10) 0 var(--app-space-3); width: 100%; }
.app-select:disabled { cursor: not-allowed; opacity: .68; }
.app-select__chevron { color: var(--app-color-text-muted); pointer-events: none; position: absolute; right: var(--app-space-3); }
.app-field__message { color: var(--app-color-text-muted); font-size: var(--app-type-caption-size); line-height: var(--app-type-caption-line-height); }
.app-field__message--error { color: var(--app-color-error); }
</style>
