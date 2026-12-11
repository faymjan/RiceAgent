<template>
  <section class="farm-group" :class="{ 'farm-group--selected': selected }" :aria-labelledby="`farm-group-${index}`">
    <header>
      <div>
        <span>农场</span>
        <h2 :id="`farm-group-${index}`">{{ group.name }}</h2>
      </div>
      <button type="button" class="farm-group__scope" :aria-label="`查看 ${group.name} 的田块`" @click="emit('open-farm', group.farmId)">{{ group.fields.length }} 块已授权田块</button>
    </header>
    <ul class="farm-group__fields">
      <FieldCard v-for="field in group.fields" :key="field.fieldId" :field="field" @open="emit('open', $event)" />
    </ul>
  </section>
</template>

<script setup lang="ts">
import type { FarmGroupPresentation } from '@/domain/farm'
import FieldCard from './FieldCard.vue'

defineProps<{ group: FarmGroupPresentation; index: number; selected?: boolean }>()
const emit = defineEmits<{ (event: 'open', fieldId: string): void; (event: 'open-farm', farmId: string): void }>()
</script>

<style scoped>
.farm-group { display: grid; gap: var(--v2-space-4); }
.farm-group { border-top: var(--v2-divider); padding-top: var(--v2-space-5); }
.farm-group--selected { border-top-color: var(--v2-color-data-primary); }
.farm-group > header { align-items: end; display: flex; gap: var(--v2-space-4); justify-content: space-between; }
.farm-group > header > div { display: grid; gap: var(--v2-space-1); }
.farm-group header span { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.farm-group h2 { font: var(--v2-type-section-title); margin: 0; }
.farm-group__scope { background: transparent; border: 0; color: var(--v2-color-text-secondary); cursor: pointer; font: var(--v2-type-label); min-height: var(--v2-control-sm); padding: 0; }
.farm-group__scope:hover { color: var(--v2-color-brand-hover); }
.farm-group__scope:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.farm-group__fields { list-style: none; margin: 0; padding: 0; }

@media (max-width: 767px) {
  .farm-group > header { align-items: flex-start; flex-direction: column; gap: var(--v2-space-1); }
}
</style>
