<template>
  <AnalysisPageShell>
    <template #header><nav class="result-detail-page__breadcrumb" aria-label="面包屑"><RouterLink :to="returnTarget"><ArrowLeft :size="16" aria-hidden="true" />{{ returnLabel }}</RouterLink><span>成果详情</span></nav></template>
    <div v-if="state.loading.value" class="result-detail-page__loading" role="status" aria-live="polite" aria-label="正在加载结果"><AppSkeleton height="42px" width="55%" /><AppSkeleton height="240px" /><AppSkeleton height="44px" /></div>
    <section v-else-if="state.errorKind.value" class="result-detail-page__error" role="alert"><ShieldX v-if="state.errorKind.value === 'forbidden'" :size="34" aria-hidden="true" /><FileQuestion v-else :size="34" aria-hidden="true" /><h1>{{ errorTitle }}</h1><p>{{ errorMessage }}</p><AppButton variant="secondary" @click="router.push({ name: ROUTE_NAMES.results })">返回成果列表</AppButton></section>
    <template v-else-if="state.result.value">
      <AppPageHeader variant="entity" :title="state.result.value.title" :description="`${state.result.value.fieldLabel} · ${state.result.value.seasonLabel}`"><template #eyebrow>{{ state.result.value.sourceLabel }}</template><template #actions><div class="result-detail-page__header-actions"><AppStatus state="neutral">{{ state.result.value.executionStatusLabel }}</AppStatus><AppStatus state="success">{{ state.result.value.readabilityStatusLabel }}</AppStatus></div></template></AppPageHeader>
      <AppTabs v-model="activeTab" :items="tabs" label="结果详情分区" id-prefix="result-detail" />
      <main ref="panel" class="result-detail-page__panel" role="tabpanel" :id="`result-detail-panel-${activeTab}`" :aria-labelledby="`result-detail-tab-${activeTab}`" tabindex="0">
        <ResultOverview v-if="activeTab === 'overview'" :result="state.result.value" :spatial="state.spatial.value" :spatial-loading="state.spatialLoading.value" @ask-assistant="openAssistant" @open-field="openField" />
        <ResultEvidence v-else-if="activeTab === 'evidence'" :result="state.result.value" @open-knowledge="openKnowledge" />
        <template v-else-if="state.result.value.artifacts.length"><p v-if="downloadError" role="alert">{{ downloadError }}</p><ResultFiles :artifacts="state.result.value.artifacts" @download="downloadVerifiedArtifact" /><p>下载不代表已下发农机或执行施肥。</p></template>
        <ResultArtifactBoundary v-else />
      </main>
    </template>
  </AnalysisPageShell>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { ArrowLeft, FileQuestion, ShieldX } from '@lucide/vue'
import { AppButton, AppPageHeader, AppSkeleton, AppStatus, AppTabs } from '@/design'
import { downloadAlgorithmRegistryResultFile } from '@/api/algorithms'
import type { ArtifactForUser } from '@/domain/artifact'
import { ROUTE_NAMES } from '@/router/routeNames'
import { isSafeEntityId } from '@/router/access'
import { useResultDetail } from '@/presentation/composables/useResultDetail'
import { useAnalysisContextProjection } from '@/presentation/composables/useAnalysisContextProjection'
import { handoffReturnLabel, handoffReturnTarget, resultHandoffQuery } from '@/presentation/composables/useCrossModuleHandoff'
import { useConversationStore } from '@/stores/conversation'
import AnalysisPageShell from '@/presentation/components/analysis/AnalysisPageShell.vue'
import ResultOverview from '@/presentation/components/results/ResultOverview.vue'
import ResultEvidence from '@/presentation/components/results/ResultEvidence.vue'
import ResultArtifactBoundary from '@/presentation/components/results/ResultArtifactBoundary.vue'
import ResultFiles from '@/presentation/components/results/ResultFiles.vue'

const router = useRouter()
const route = useRoute()
const state = useResultDetail()
const conversation = useConversationStore()
const activeTab = ref('overview')
const panel = ref<HTMLElement | null>(null)
const allTabs = [{ id: 'overview', label: '成果' }, { id: 'evidence', label: '依据' }, { id: 'files', label: '文件状态' }]
const tabs = computed(() => allTabs.filter(tab => tab.id !== 'evidence' || Boolean(state.result.value && (state.result.value.evidence.length || state.result.value.dataSources.length))))
const errorTitle = computed(() => state.errorKind.value === 'forbidden' ? '无权查看此结果' : state.errorKind.value === 'not_found' ? '没有找到此结果' : '结果暂时不可用')
const errorMessage = computed(() => state.errorKind.value === 'forbidden' ? '当前账号没有访问此结果的权限。' : state.errorKind.value === 'not_found' ? '该结果不存在、无法在限定范围内解析，或已不在当前授权范围。' : '结果服务暂时无法响应，请稍后重试。')
const returnTarget = computed(() => handoffReturnTarget(route) ?? { name: ROUTE_NAMES.results })
const returnLabel = computed(() => handoffReturnTarget(route) ? handoffReturnLabel(route.query) : '返回可读成果')
const downloading = ref(false), downloadError = ref('')
watch(tabs, available => {
  const requested = typeof route.query.tab === 'string' ? route.query.tab : 'overview'
  activeTab.value = available.some(tab => tab.id === requested) ? requested : 'overview'
}, { immediate: true })
watch(activeTab, tab => {
  if (route.query.tab !== tab) void router.replace({ query: { ...route.query, tab } })
})

useAnalysisContextProjection(() => {
  const result = state.result.value
  if (!result) return { mode: 'output', title: '成果输出', scope: [], inputSummary: [], activity: null, output: state.loading.value ? { label: '正在核验成果', tone: 'primary', evidence: [], evidenceCount: 0, artifactCount: 0 } : null }
  return {
    mode: 'output', title: result.title, scope: [result.fieldLabel, result.seasonLabel], inputSummary: result.dataSources.map(item => `${item.label}：${item.detail}`),
    activity: { label: result.executionStatusLabel, tone: 'neutral', message: '执行状态与成果可读状态独立呈现。' },
    output: { label: result.readabilityStatusLabel, tone: 'success', evidence: result.evidence, evidenceCount: result.evidence.length, artifactCount: 0 },
    spatial: state.spatial.value?.fallback ? { activeLayer: '无活动图层', renderabilityLabel: state.spatial.value.fallback.title, spatialReferenceLabel: '未用于地图', extentLabel: '未用于地图', legendEntries: [] } : null,
  }
})

function openAssistant() {
  const result = state.result.value
  if (!result) return
  conversation.setDraft(`请解释“${result.title}”中的关键结果、字段含义和下一步；不要改变算法结果，也请区分资料依据。`)
  void router.push({ name: ROUTE_NAMES.assistant, query: resultHandoffQuery(result.resultId, activeTab.value) })
}
function openField() { const fieldId = state.result.value?.fieldId; if (fieldId && isSafeEntityId(fieldId)) void router.push({ name: ROUTE_NAMES.fieldDetail, params: { fieldId } }) }
function openKnowledge() {
  const result = state.result.value
  if (!result) return
  void router.push({ name: ROUTE_NAMES.knowledge, query: resultHandoffQuery(result.resultId, 'evidence') })
}
async function downloadVerifiedArtifact(artifact: ArtifactForUser) {
  if (downloading.value || !artifact.downloadable || !artifact.downloadUrl || !state.result.value?.artifacts.some(item => item.id === artifact.id && item.downloadUrl === artifact.downloadUrl)) return
  downloading.value = true; downloadError.value = ''
  try { await downloadAlgorithmRegistryResultFile(artifact.downloadUrl, artifact.name) }
  catch { downloadError.value = '文件读取失败，请刷新核验状态后重试。' }
  finally { downloading.value = false }
}
</script>

<style scoped>
.result-detail-page__breadcrumb { align-items: center; background: var(--v2-color-navigation-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-tertiary); display: flex; flex-wrap: wrap; font: var(--v2-type-caption); gap: var(--v2-space-3); justify-content: space-between; padding: var(--v2-space-2) var(--v2-space-3); }.result-detail-page__breadcrumb a { align-items: center; color: var(--v2-color-brand-active); display: inline-flex; font: var(--v2-type-label); gap: var(--v2-space-2); text-decoration: none; }.result-detail-page__breadcrumb a:focus-visible { outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }.result-detail-page__loading { display: grid; gap: var(--v2-space-4); }.result-detail-page__error { align-items: center; display: flex; flex-direction: column; gap: var(--v2-space-3); justify-content: center; min-height: 60vh; text-align: center; }.result-detail-page__error svg { color: var(--v2-color-state-warning); }.result-detail-page__error h1 { font: var(--v2-type-page-title); margin: 0; }.result-detail-page__error p { color: var(--v2-color-text-secondary); margin: 0; max-width: 52ch; }.result-detail-page__header-actions { align-items: center; display: flex; flex-wrap: wrap; gap: var(--v2-space-3); }.result-detail-page__panel { background: var(--v2-color-group-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); outline: none; padding: var(--v2-space-6); }.result-detail-page__panel:focus-visible { outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
@media (max-width: 767px) { .result-detail-page__breadcrumb a { min-height: var(--v2-touch-target-min); }.result-detail-page__header-actions { align-items: flex-start; flex-direction: column; }.result-detail-page__error { min-height: 50vh; }.result-detail-page__panel { padding: var(--v2-space-4); } }
</style>
