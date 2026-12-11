<template>
  <article class="task-summary-card" role="link" tabindex="0" :aria-label="`查看任务：${task.title}`" @click="emit('view', task.taskId)" @keydown.enter="emit('view', task.taskId)" @keydown.space.prevent="emit('view', task.taskId)">
    <div class="task-summary-card__icon" :class="`task-summary-card__icon--${task.status}`" aria-hidden="true"><LoaderCircle v-if="task.status === 'working'" :size="21" /><TriangleAlert v-else-if="task.status === 'needs_attention' || task.status === 'failed'" :size="21" /><ClipboardCheck v-else :size="21" /></div>
    <div class="task-summary-card__body"><header><div><h2>{{ task.title }}</h2><p>{{ task.fieldLabel }} · {{ task.seasonLabel }}</p></div><AppStatus :state="statusTone">{{ activityLabel }}</AppStatus></header><p>{{ activityMessage }}</p><footer><span>{{ timeLabel(task.createdAt) }}</span><AppButton size="small" variant="secondary" @click.stop="emit('view', task.taskId)">查看任务</AppButton></footer></div>
  </article>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { ClipboardCheck, LoaderCircle, TriangleAlert } from '@lucide/vue'
import { AppButton, AppStatus } from '@/design'
import type { TaskPresentation } from '@/domain/task'
const props = defineProps<{ task: TaskPresentation }>()
const emit = defineEmits<{ (event: 'view', taskId: string): void }>()
const statusTone = computed(() => props.task.status === 'failed' ? 'error' : props.task.status === 'needs_attention' ? 'warning' : props.task.status === 'complete' ? props.task.result ? 'success' : 'neutral' : 'primary')
const activityLabel = computed(() => props.task.status === 'complete' ? props.task.result ? '成果可读取' : '执行已完成' : props.task.statusLabel)
const activityMessage = computed(() => props.task.status === 'complete' && !props.task.result ? '执行已完成，成果尚不可读取。' : props.task.message)
function timeLabel(value: string) { const date = new Date(value); return Number.isNaN(date.getTime()) ? '时间未登记' : date.toLocaleString('zh-CN') }
</script>
<style scoped>
.task-summary-card { cursor: pointer; display: grid; gap: var(--v2-space-4); grid-template-columns: auto minmax(0, 1fr); padding: var(--v2-space-5) 0; }
.task-summary-card:focus-visible { outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.task-summary-card__icon { align-items: center; background: var(--app-color-primary-subtle); border-radius: var(--app-radius-3); color: var(--app-color-primary); display: flex; height: 44px; justify-content: center; width: 44px; }
.task-summary-card__icon--complete { background: var(--app-color-success-subtle); color: var(--app-color-success); }.task-summary-card__icon--needs_attention { background: var(--app-color-warning-subtle); color: var(--app-color-warning); }.task-summary-card__icon--failed { background: var(--app-color-error-subtle); color: var(--app-color-error); }
.task-summary-card__body { display: grid; gap: var(--app-space-3); min-width: 0; }.task-summary-card header, .task-summary-card footer { align-items: flex-start; display: flex; gap: var(--app-space-3); justify-content: space-between; }.task-summary-card h2 { font-size: var(--app-type-h3-size); margin: 0; }.task-summary-card header p, .task-summary-card__body > p, .task-summary-card footer span { color: var(--app-color-text-secondary); margin: var(--app-space-1) 0 0; }.task-summary-card__body > p { line-height: var(--app-type-body-line-height); }.task-summary-card footer span { font-size: var(--app-type-caption-size); margin: 0; }
@media (max-width: 767px) { .task-summary-card { grid-template-columns: 1fr; padding-block: var(--v2-space-4); } .task-summary-card header, .task-summary-card footer { align-items: flex-start; flex-direction: column; } }
</style>
