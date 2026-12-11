<template>
  <ol class="evidence-list" aria-label="知识依据列表">
    <EvidenceItem v-for="(item, index) in evidence" :key="`${item.sourceTitle}:${item.trustedPageStart ?? 'source'}:${index}`" :item="item" />
  </ol>
</template>

<script setup lang="ts">
import type { EvidenceForUser } from '@/domain/evidence'
import EvidenceItem from './EvidenceItem.vue'
defineProps<{ evidence: readonly EvidenceForUser[] }>()
</script>

<style scoped>
.evidence-list { list-style: none; margin: 0; padding: 0; }
</style>
