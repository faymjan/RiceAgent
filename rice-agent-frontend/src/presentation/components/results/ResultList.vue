<template><div class="result-list"><ResultCard v-for="result in results" :key="result.resultId" :result="result" @view="emit('view', $event)" /></div></template>
<script setup lang="ts">
import type { ResultPresentation } from '@/domain/result'
import ResultCard from './ResultCard.vue'
defineProps<{ results: ResultPresentation[] }>()
const emit = defineEmits<{ (event: 'view', resultId: string): void }>()
</script>
<style scoped>.result-list { background: var(--v2-color-result-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); display: grid; overflow: hidden; padding-inline: var(--v2-space-4); }.result-list :deep(.result-card + .result-card) { border-top: var(--v2-divider); }</style>
