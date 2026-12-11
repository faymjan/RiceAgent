<template>
  <SpatialResultWorkspace :result="result" :spatial="spatial" :loading="spatialLoading" />
</template>
<script setup lang="ts">
import type { ResultPresentation } from '@/domain/result'
import type { SpatialWorkspacePresentation } from '@/domain/spatial'
import SpatialResultWorkspace from '@/presentation/components/spatial/SpatialResultWorkspace.vue'
defineProps<{ result: ResultPresentation; spatial: SpatialWorkspacePresentation | null; spatialLoading: boolean }>()
</script>
