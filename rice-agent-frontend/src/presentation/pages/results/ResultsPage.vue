<template>
  <AnalysisPageShell>
    <template #header><AppPageHeader variant="entity" title="可读成果" description="优先查看当前账号授权范围内可读取的农业成果；任务记录仅用于追溯执行过程。"><template #actions><AppButton variant="secondary" :loading="state.loading.value" @click="state.load(state.page.value, true)"><template #leading><RefreshCw :size="16" /></template>刷新</AppButton></template></AppPageHeader></template>
    <div v-if="state.loading.value" class="results-page__loading" role="status" aria-live="polite" aria-label="正在加载成果"><AppSkeleton v-for="index in 3" :key="index" height="128px" /></div>
    <AppAlert v-else-if="state.error.value" tone="error" title="成果暂时无法读取"><span role="alert">{{ state.error.value }}</span></AppAlert>
    <AppEmptyState v-else-if="!state.results.value.length" title="还没有分析结果" description="只有真实、匹配且已授权的可读成果会出现在这里。"><template #icon><FileSearch :size="24" /></template><template #actions><AppButton @click="router.push({ name: ROUTE_NAMES.assistant })">问 AI</AppButton></template></AppEmptyState>
    <template v-else><div class="results-page__filter"><AppSelect v-model="typeFilter" label="成果类型" :options="typeOptions" /><p>当前显示 {{ visibleResults.length }} 项可读成果</p></div><AppEmptyState v-if="!visibleResults.length" title="当前筛选没有成果" description="切换成果类型即可查看当前授权范围内的其他可读成果。" /><ResultList v-else :results="visibleResults" @view="viewResult" /></template>
    <footer v-if="!state.loading.value && state.totalTasks.value > pageSize" class="results-page__pagination" aria-label="成果分页"><AppButton size="small" variant="secondary" :disabled="state.page.value <= 1" @click="state.load(state.page.value - 1)">上一页</AppButton><span>第 {{ state.page.value }} 页</span><AppButton size="small" variant="secondary" :disabled="state.page.value * pageSize >= state.totalTasks.value" @click="state.load(state.page.value + 1)">下一页</AppButton></footer>
  </AnalysisPageShell>
</template>

<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { FileSearch, RefreshCw } from '@lucide/vue'
import { AppAlert, AppButton, AppEmptyState, AppPageHeader, AppSelect, AppSkeleton } from '@/design'
import { ROUTE_NAMES } from '@/router/routeNames'
import { RESULT_LIST_PAGE_SIZE } from '@/presentation/services/resultResolution'
import { useResults } from '@/presentation/composables/useResults'
import { useAnalysisContextProjection } from '@/presentation/composables/useAnalysisContextProjection'
import AnalysisPageShell from '@/presentation/components/analysis/AnalysisPageShell.vue'
import ResultList from '@/presentation/components/results/ResultList.vue'

const router = useRouter()
const state = useResults()
const pageSize = RESULT_LIST_PAGE_SIZE
const typeFilter = ref('all')
const typeOptions = [{ value: 'all', label: '全部成果' }, { value: 'cultivation', label: '栽培方案' }, { value: 'phenology', label: '生育期判断' }, { value: 'fertilizer', label: '空间追肥处方' }]
const visibleResults = computed(() => typeFilter.value === 'all' ? state.results.value : state.results.value.filter(item => item.kind === typeFilter.value))
useAnalysisContextProjection(() => ({
  mode: 'output', title: '任务与成果', scope: [], inputSummary: [], activity: null,
  output: state.loading.value ? { label: '正在核验成果', tone: 'primary', evidence: [], evidenceCount: 0, artifactCount: 0 }
    : { label: state.results.value.length ? `${state.results.value.length} 项成果可读取` : '当前页没有可读成果', tone: state.results.value.length ? 'success' : 'neutral', evidence: state.results.value.flatMap(result => result.evidence), evidenceCount: state.results.value.reduce((count, result) => count + result.evidence.length, 0), artifactCount: state.results.value.reduce((count, result) => count + result.artifacts.length, 0) },
}))
function viewResult(resultId: string) { void router.push({ name: ROUTE_NAMES.resultDetail, params: { resultId } }) }
</script>

<style scoped>
.results-page__loading { display: grid; gap: var(--v2-space-3); }.results-page__filter { align-items: end; background: var(--v2-color-group-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); display: flex; gap: var(--v2-space-4); justify-content: space-between; margin-bottom: var(--v2-space-4); padding: var(--v2-space-4); }.results-page__filter :deep(.app-select) { width: min(100%, 260px); }.results-page__filter p, .results-page__pagination span { color: var(--v2-color-text-secondary); font: var(--v2-type-caption); margin: 0; }.results-page__pagination { align-items: center; display: flex; gap: var(--v2-space-3); justify-content: center; }
@media (max-width: 767px) { .results-page__filter, .results-page__pagination { align-items: stretch; flex-direction: column; }.results-page__filter :deep(.app-select) { width: 100%; } }
</style>
