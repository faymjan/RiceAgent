<template><EvidencePanel :evidence="result.evidence" :data-sources="result.dataSources" @open-knowledge="emit('open-knowledge')" /></template>
<script setup lang="ts">
import type { ResultPresentation } from '@/domain/result'
import EvidencePanel from '@/presentation/components/evidence/EvidencePanel.vue'
defineProps<{ result: ResultPresentation }>()
const emit = defineEmits<{ (event: 'open-knowledge'): void }>()
</script>
