<template>
  <AnalysisPageShell>
    <template #header><nav class="task-detail-page__breadcrumb" aria-label="面包屑"><RouterLink :to="returnTarget"><ArrowLeft :size="16" aria-hidden="true" />{{ returnLabel }}</RouterLink><span>任务详情</span></nav></template>
    <div v-if="state.loading.value" class="task-detail-page__loading" role="status" aria-live="polite" aria-label="正在加载任务详情"><AppSkeleton height="42px" width="55%" /><AppSkeleton height="280px" /></div>
    <section v-else-if="state.errorKind.value" class="task-detail-page__error" role="alert"><ShieldX v-if="state.errorKind.value === 'forbidden'" :size="34" aria-hidden="true" /><FileQuestion v-else :size="34" aria-hidden="true" /><h1>{{ errorTitle }}</h1><p>{{ errorMessage }}</p><AppButton variant="secondary" @click="router.push({ name: ROUTE_NAMES.tasks })">返回任务记录</AppButton></section>
    <template v-else-if="state.task.value">
      <AppPageHeader variant="entity" :title="state.task.value.title" :description="`${state.task.value.fieldLabel} · ${state.task.value.seasonLabel}`"><template #eyebrow>执行记录 · {{ state.task.value.sourceLabel }}</template><template #actions><AppStatus :state="taskHeaderTone">{{ taskHeaderLabel }}</AppStatus></template></AppPageHeader>
      <main role="region" aria-label="任务生命周期"><TaskDetailOverview :task="state.task.value" @view-result="viewResult" @ask-ai="router.push({ name: ROUTE_NAMES.assistant })" /></main>
    </template>
  </AnalysisPageShell>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ArrowLeft, FileQuestion, ShieldX } from '@lucide/vue'
import { AppButton, AppPageHeader, AppSkeleton, AppStatus } from '@/design'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useTaskDetail } from '@/presentation/composables/useTaskDetail'
import { useAnalysisContextProjection } from '@/presentation/composables/useAnalysisContextProjection'
import { handoffReturnLabel, handoffReturnTarget } from '@/presentation/composables/useCrossModuleHandoff'
import AnalysisPageShell from '@/presentation/components/analysis/AnalysisPageShell.vue'
import TaskDetailOverview from '@/presentation/components/tasks/TaskDetailOverview.vue'

const router = useRouter()
const route = useRoute()
const state = useTaskDetail()
const errorTitle = computed(() => state.errorKind.value === 'forbidden' ? '无权查看此任务' : state.errorKind.value === 'not_found' ? '没有找到此任务' : '任务暂时不可用')
const errorMessage = computed(() => state.errorKind.value === 'forbidden' ? '当前账号没有访问此任务的权限。' : state.errorKind.value === 'not_found' ? '该任务不存在或已不在当前授权范围。' : '任务服务暂时无法响应，请稍后重试。')
const taskHeaderLabel = computed(() => state.task.value?.status === 'complete' ? '执行已完成' : state.task.value?.statusLabel || '正在核验')
const taskHeaderTone = computed(() => state.task.value?.status === 'failed' ? 'error' : state.task.value?.status === 'needs_attention' ? 'warning' : state.task.value?.status === 'working' ? 'primary' : 'neutral')
const returnTarget = computed(() => handoffReturnTarget(route) ?? { name: ROUTE_NAMES.tasks })
const returnLabel = computed(() => handoffReturnTarget(route) ? handoffReturnLabel(route.query) : '返回任务记录')

useAnalysisContextProjection(() => {
  const task = state.task.value
  if (!task) return { mode: 'activity', title: '任务记录', scope: [], inputSummary: [], activity: state.loading.value ? { label: '正在加载', tone: 'primary', message: '正在核验授权任务。' } : null, output: null }
  const tone = task.status === 'failed' ? 'error' : task.status === 'needs_attention' ? 'warning' : task.status === 'working' ? 'primary' : 'neutral'
  return {
    mode: 'activity', title: task.title, scope: [task.fieldLabel, task.seasonLabel], inputSummary: [],
    activity: { label: task.status === 'complete' ? '执行已完成' : task.statusLabel, tone, message: task.status === 'complete' && !task.result ? '执行已完成，成果尚不可读取。' : task.message, readableResultId: task.result?.resultId },
    output: task.result ? { label: '成果可读取', tone: 'success', evidence: task.result.evidence, evidenceCount: task.result.evidence.length, artifactCount: 0 } : null,
  }
})

function viewResult(resultId: string) { void router.push({ name: ROUTE_NAMES.resultDetail, params: { resultId }, query: route.query }) }
</script>

<style scoped>
.task-detail-page__breadcrumb { align-items: center; background: var(--v2-color-navigation-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-tertiary); display: flex; flex-wrap: wrap; font: var(--v2-type-caption); gap: var(--v2-space-3); justify-content: space-between; padding: var(--v2-space-2) var(--v2-space-3); }.task-detail-page__breadcrumb a { align-items: center; color: var(--v2-color-brand-active); display: inline-flex; font: var(--v2-type-label); gap: var(--v2-space-2); text-decoration: none; }.task-detail-page__breadcrumb a:focus-visible { outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }.task-detail-page__loading { display: grid; gap: var(--v2-space-4); }.task-detail-page__error { align-items: center; display: flex; flex-direction: column; gap: var(--v2-space-3); justify-content: center; min-height: 60vh; text-align: center; }.task-detail-page__error svg { color: var(--v2-color-state-warning); }.task-detail-page__error h1 { font: var(--v2-type-page-title); margin: 0; }.task-detail-page__error p { color: var(--v2-color-text-secondary); margin: 0; }.task-detail-page__error + main, main:focus-visible { outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
@media (max-width: 767px) { .task-detail-page__breadcrumb a { min-height: var(--v2-touch-target-min); }.task-detail-page__error { min-height: 50vh; }.task-detail-page__error, .task-detail-page__error + main, main { padding-bottom: 92px; } }
</style>
