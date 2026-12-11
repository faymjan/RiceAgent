<template><div class="task-list"><TaskSummaryCard v-for="task in tasks" :key="task.taskId" :task="task" @view="emit('view', $event)" /></div></template>
<script setup lang="ts">
import type { TaskPresentation } from '@/domain/task'
import TaskSummaryCard from './TaskSummaryCard.vue'
defineProps<{ tasks: TaskPresentation[] }>()
const emit = defineEmits<{ (event: 'view', taskId: string): void }>()
</script>
<style scoped>.task-list { display: grid; }.task-list :deep(.task-summary-card + .task-summary-card) { border-top: var(--v2-divider); }</style>
