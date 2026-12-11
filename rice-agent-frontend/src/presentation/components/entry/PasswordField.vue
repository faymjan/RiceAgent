<template>
  <div class="password-field">
    <label class="password-field__label" :for="inputId">{{ label }}<span v-if="required" aria-hidden="true"> *</span></label>
    <span class="password-field__control">
      <input
        :id="inputId"
        class="password-field__input"
        :value="modelValue"
        :type="visible ? 'text' : 'password'"
        :name="name"
        :autocomplete="autocomplete"
        :disabled="disabled"
        :required="required"
        @input="emitValue"
      />
      <button
        class="password-field__toggle"
        type="button"
        :disabled="disabled"
        :aria-label="visible ? '隐藏密码' : '显示密码'"
        :aria-pressed="visible"
        @click="visible = !visible"
      >
        <EyeOff v-if="visible" :size="18" aria-hidden="true" />
        <Eye v-else :size="18" aria-hidden="true" />
      </button>
    </span>
  </div>
</template>

<script setup lang="ts">
import { getCurrentInstance, ref } from 'vue'
import { Eye, EyeOff } from '@lucide/vue'

withDefaults(defineProps<{
  modelValue?: string
  label?: string
  name?: string
  autocomplete?: string
  disabled?: boolean
  required?: boolean
}>(), {
  modelValue: '',
  label: '密码',
  name: 'password',
  autocomplete: 'current-password',
  disabled: false,
  required: false,
})

const emit = defineEmits<{ (event: 'update:modelValue', value: string): void }>()
const inputId = `entry-password-${getCurrentInstance()?.uid ?? 0}`
const visible = ref(false)

function emitValue(event: Event) {
  emit('update:modelValue', (event.target as HTMLInputElement).value)
}
</script>

<style scoped>
.password-field { color: var(--v2-color-text-primary); display: grid; gap: var(--v2-space-2); }
.password-field__label { font: var(--v2-type-label); }
.password-field__control {
  align-items: center;
  background: var(--v2-color-section-surface);
  border: 1px solid var(--v2-color-border-strong);
  border-radius: var(--v2-radius-control);
  display: flex;
  min-height: var(--v2-control-lg);
  transition: border-color var(--v2-motion-fast), box-shadow var(--v2-motion-fast);
}
.password-field__control:focus-within { border-color: var(--v2-color-brand-active); box-shadow: var(--v2-focus-ring); }
.password-field__input { background: transparent; border: 0; color: var(--v2-color-text-primary); flex: 1; font: var(--v2-type-body); height: 46px; min-width: 0; outline: 0; padding: 0 var(--v2-space-3); }
.password-field__toggle { align-items: center; background: transparent; border-radius: var(--v2-radius-control); color: var(--v2-color-text-tertiary); display: inline-flex; flex: 0 0 48px; height: 48px; justify-content: center; }
.password-field__toggle:hover:not(:disabled) { color: var(--v2-color-brand-active); }
.password-field__toggle:disabled { cursor: not-allowed; opacity: .55; }
</style>
