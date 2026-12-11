<template>
  <li class="field-row">
    <button type="button" class="field-row__action" :aria-label="`进入田块：${field.name}`" @click="emit('open', field.fieldId)">
      <span class="field-row__icon" aria-hidden="true"><MapPin :size="19" /></span>
      <span class="field-row__identity">
        <strong>{{ field.name }}</strong>
        <small>{{ field.areaLabel }}</small>
      </span>
      <span class="field-row__season">
        <small>生产季</small>
        <strong>{{ field.seasonLabel }}</strong>
      </span>
      <span class="field-row__enter">进入田块<ArrowRight :size="17" aria-hidden="true" /></span>
    </button>
  </li>
</template>

<script setup lang="ts">
import { ArrowRight, MapPin } from '@lucide/vue'
import type { FieldCardPresentation } from '@/domain/farm'

defineProps<{ field: FieldCardPresentation }>()
const emit = defineEmits<{ (event: 'open', fieldId: string): void }>()
</script>

<style scoped>
.field-row { border-bottom: var(--v2-divider); }
.field-row__action { align-items: center; background: transparent; border: 0; color: var(--v2-color-text-primary); display: grid; gap: var(--v2-space-4); grid-template-columns: auto minmax(0, 1fr) minmax(140px, .45fr) auto; min-height: 72px; padding: var(--v2-space-3) var(--v2-space-2); text-align: left; width: 100%; }
.field-row__action:hover { background: var(--v2-color-bg-surface-secondary); }
.field-row__action:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); position: relative; }
.field-row__icon { align-items: center; background: var(--v2-color-bg-surface-secondary); border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: flex; height: var(--v2-control-md); justify-content: center; width: var(--v2-control-md); }
.field-row__identity, .field-row__season { display: grid; gap: var(--v2-space-1); min-width: 0; }
.field-row__identity strong, .field-row__season strong { font: var(--v2-type-label); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.field-row__identity small, .field-row__season small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.field-row__enter { align-items: center; color: var(--v2-color-brand-hover); display: inline-flex; font: var(--v2-type-label); gap: var(--v2-space-1); white-space: nowrap; }

@media (max-width: 767px) {
  .field-row__action { gap: var(--v2-space-2) var(--v2-space-3); grid-template-columns: auto minmax(0, 1fr) auto; padding-block: var(--v2-space-4); }
  .field-row__season { grid-column: 2 / -1; grid-row: 2; }
  .field-row__enter { grid-column: 3; grid-row: 1; }
}
</style>
