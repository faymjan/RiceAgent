<template><ArtifactPanel :artifacts="artifacts" @download="emit('download', $event)" /></template>
<script setup lang="ts">
import type { ArtifactForUser } from '@/domain/artifact'
import ArtifactPanel from '@/presentation/components/artifacts/ArtifactPanel.vue'
defineProps<{ artifacts: ArtifactForUser[] }>()
const emit = defineEmits<{ (event: 'download', artifact: ArtifactForUser): void }>()
</script>
