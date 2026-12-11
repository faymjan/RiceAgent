<template>
  <AnalysisPageShell>
    <template #header><AppPageHeader title="任务记录" description="任务用于追溯执行生命周期；可读取的业务成果始终在“任务与成果”中优先呈现。"><template #actions><AppButton variant="secondary" :loading="state.loading.value" @click="state.load(state.page.value)"><template #leading><RefreshCw :size="16" /></template>刷新</AppButton></template></AppPageHeader></template>

    <div class="tasks-page__filters"><AppSelect v-model="filter" label="活动状态" :options="filterOptions" /><p>{{ filteredTasks.length }} 条当前页活动</p></div>
    <div v-if="state.loading.value" class="tasks-page__loading" role="status" aria-live="polite" aria-label="正在加载任务"><AppSkeleton v-for="index in 4" :key="index" height="112px" /></div>
    <AppAlert v-else-if="state.error.value" tone="error" title="任务记录未能加载"><span role="alert">{{ state.error.value }}</span></AppAlert>
    <AppEmptyState v-else-if="!state.tasks.value.length" title="还没有任务记录" description="通过智能助手发起的真实分析任务会显示在这里。"><template #icon><ClipboardList :size="24" /></template><template #actions><AppButton @click="router.push({ name: ROUTE_NAMES.assistant })">问 AI</AppButton></template></AppEmptyState>
    <AppEmptyState v-else-if="!filteredTasks.length" title="当前筛选没有活动" description="切换状态筛选即可查看其他真实任务记录。" />
    <TaskList v-else :tasks="filteredTasks" @view="viewTask" />
    <footer v-if="!state.loading.value && state.total.value > state.pageSize" class="tasks-page__pagination" aria-label="任务分页"><AppButton size="small" variant="secondary" :disabled="state.page.value <= 1" @click="state.load(state.page.value - 1)">上一页</AppButton><span>第 {{ state.page.value }} 页</span><AppButton size="small" variant="secondary" :disabled="state.page.value * state.pageSize >= state.total.value" @click="state.load(state.page.value + 1)">下一页</AppButton></footer>
  </AnalysisPageShell>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ClipboardList, RefreshCw } from '@lucide/vue'
import { AppAlert, AppButton, AppEmptyState, AppPageHeader, AppSelect, AppSkeleton } from '@/design'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useTasks } from '@/presentation/composables/useTasks'
import { useAnalysisContextProjection } from '@/presentation/composables/useAnalysisContextProjection'
import AnalysisPageShell from '@/presentation/components/analysis/AnalysisPageShell.vue'
import TaskList from '@/presentation/components/tasks/TaskList.vue'

const router = useRouter()
const state = useTasks()
const filter = ref('all')
const filterOptions = [
  { value: 'all', label: '全部任务' }, { value: 'working', label: '处理中' },
  { value: 'attention', label: '需要处理' }, { value: 'complete', label: '执行完成' },
]
const filteredTasks = computed(() => state.tasks.value.filter(task => filter.value === 'all'
  || (filter.value === 'attention' ? ['needs_attention', 'failed', 'unavailable'].includes(task.status) : task.status === filter.value)))

useAnalysisContextProjection(() => {
  const working = state.tasks.value.filter(task => task.status === 'working').length
  const attention = state.tasks.value.filter(task => ['needs_attention', 'failed', 'unavailable'].includes(task.status)).length
  return {
  mode: 'activity', title: '任务记录', scope: [], inputSummary: [], output: null,
    activity: state.loading.value ? { label: '正在加载', tone: 'primary', message: '正在读取当前账号授权范围内的活动。' }
      : { label: attention ? `${attention} 项需要处理` : working ? `${working} 项进行中` : '当前页活动已结束', tone: attention ? 'warning' : working ? 'primary' : 'neutral', message: `当前页共 ${state.tasks.value.length} 条真实任务记录。` },
  }
})

function viewTask(taskId: string) { void router.push({ name: ROUTE_NAMES.taskDetail, params: { taskId } }) }
</script>

<style scoped>
.tasks-page__filters { align-items: end; display: flex; gap: var(--v2-space-4); justify-content: space-between; }.tasks-page__filters :deep(.app-select) { width: min(100%, 240px); }.tasks-page__filters p, .tasks-page__pagination span { color: var(--v2-color-text-secondary); font: var(--v2-type-caption); margin: 0; }.tasks-page__loading { display: grid; gap: var(--v2-space-3); }.tasks-page__pagination { align-items: center; display: flex; gap: var(--v2-space-3); justify-content: center; }
@media (max-width: 767px) { .tasks-page__filters { align-items: stretch; flex-direction: column; }.tasks-page__filters :deep(.app-select) { width: 100%; } }
</style>
