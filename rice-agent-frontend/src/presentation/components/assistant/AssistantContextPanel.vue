<template>
  <section class="assistant-context-panel" aria-labelledby="assistant-context-title">
    <header class="assistant-context-panel__header">
      <div><h2 id="assistant-context-title">当前上下文</h2></div>
      <AppIconButton label="收起上下文面板" variant="ghost" size="small" aria-expanded="true" @click="closePanel"><PanelRightClose :size="18" /></AppIconButton>
    </header>

    <AppTabs v-model="activeTab" :items="tabs" label="工作台上下文" id-prefix="assistant-context" />

    <div v-if="activeTab === 'context'" id="assistant-context-panel-context" role="tabpanel" aria-labelledby="assistant-context-tab-context" class="assistant-context-panel__body">
      <section class="panel-section">
        <h3>生产范围</h3>
        <dl class="scope-list">
          <div><dt>田块</dt><dd>{{ contextStore.currentField?.field_name || '未选择' }}</dd></div>
          <div><dt>生产季</dt><dd>{{ contextStore.currentSeason?.season_name || '未选择，不会自动猜测' }}</dd></div>
        </dl>
        <div v-if="compactStatuses.length" class="scope-statuses" aria-label="当前数据状态">
          <AppStatus v-for="status in compactStatuses" :key="status.label" :state="status.tone">{{ status.label }}</AppStatus>
        </div>
        <AppStatus :state="contextComplete ? 'success' : 'warning'">{{ contextComplete ? '生产上下文已确认' : '专业分析需要补充上下文' }}</AppStatus>
      </section>
      <section class="panel-section">
        <h3>切换范围</h3>
        <p>选项只来自当前账号已获授权的目录。</p>
        <AppSelect :model-value="contextStore.selection.farmId" label="农场" placeholder="选择农场" :options="farmOptions" @update:model-value="changeFarm" />
        <AppSelect :model-value="contextStore.selection.fieldId" label="田块" placeholder="选择田块" :options="fieldOptions" :disabled="!contextStore.selection.farmId" @update:model-value="changeField" />
        <AppSelect :model-value="contextStore.selection.seasonId" label="生产季" placeholder="选择生产季" :options="seasonOptions" :disabled="!contextStore.selection.fieldId" @update:model-value="changeSeason" />
        <AppButton v-if="contextStore.selection.farmId" size="small" variant="ghost" @click="clearSelection">清除当前选择</AppButton>
      </section>
    </div>

    <div v-else-if="activeTab === 'data'" id="assistant-context-panel-data" role="tabpanel" aria-labelledby="assistant-context-tab-data" class="assistant-context-panel__body">
      <section class="panel-section">
        <h3>当前可用数据</h3>
        <ul class="panel-rows">
          <li v-for="asset in assetRows" :key="asset.id">
            <Database :size="17" aria-hidden="true" />
            <span><strong>{{ asset.name }}</strong><small>{{ asset.captureDate }}</small></span>
            <AppStatus :state="asset.tone">{{ asset.label }}</AppStatus>
          </li>
        </ul>
      </section>
      <AppAlert v-if="bandUnresolved" tone="warning" title="多光谱波段信息待确认">系统不会根据文件名或影像内容猜测波段，也不会在条件未满足时继续生成处方。</AppAlert>
      <AppAlert v-if="workspaceStore.error" tone="error" title="数据上下文未能加载"><span role="alert">请重新选择范围或稍后重试。</span></AppAlert>
    </div>

    <div v-else-if="activeTab === 'activity'" id="assistant-context-panel-activity" role="tabpanel" aria-labelledby="assistant-context-tab-activity" class="assistant-context-panel__body">
      <section v-if="actionPlan.visible" class="panel-section">
        <h3>{{ actionPlan.title }}</h3>
        <ol class="plan-list">
          <li v-for="step in actionPlan.steps.slice(0, 5)" :key="step.id" :class="`plan-list__item--${step.status}`"><span aria-hidden="true" />{{ step.label }}</li>
        </ol>
      </section>
      <section v-if="latestExecution" class="panel-section" aria-live="polite">
        <h3>当前进度</h3>
        <AppStatus :state="semanticTone(latestExecution.status)">{{ latestExecution.title }}</AppStatus>
        <p>{{ latestExecution.message }}</p>
        <ul class="panel-rows panel-rows--plain"><li v-for="stage in latestExecution.stages.slice(0, 5)" :key="stage.id"><span><strong>{{ stage.label }}</strong><small v-if="stage.detail">{{ stage.detail }}</small></span></li></ul>
      </section>
      <section v-else-if="recentTask" class="panel-section">
        <h3>最近任务</h3>
        <AppStatus :state="semanticTone(recentTask.status)">{{ recentTask.title }}</AppStatus>
        <p>{{ recentTask.message }}</p>
      </section>
    </div>

    <div v-else id="assistant-context-panel-output" role="tabpanel" aria-labelledby="assistant-context-tab-output" class="assistant-context-panel__body">
      <section v-if="latestResult" class="panel-section">
        <h3>{{ latestResult.title }}</h3>
        <AppStatus state="success">成果可查看</AppStatus>
        <p>{{ latestResult.summary }}</p>
        <dl v-if="latestResult.metrics.length" class="output-metrics"><div v-for="metric in latestResult.metrics.slice(0, 3)" :key="metric.label"><dt>{{ metric.label }}</dt><dd>{{ metric.value }}</dd></div></dl>
        <AppButton @click="viewResult(latestResult.resultId)">打开完整结果</AppButton>
      </section>
      <section v-if="evidenceCount" class="panel-section">
        <h3>资料依据</h3>
        <p>本次回答包含 {{ evidenceCount }} 条资料依据。</p>
        <ul class="provenance-summary"><li v-if="pageLevelCount">{{ pageLevelCount }} 条具有可信页码</li><li v-if="sourceOnlyCount">{{ sourceOnlyCount }} 条仅支持来源级引用</li></ul>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watchEffect } from 'vue'
import { storeToRefs } from 'pinia'
import { Database, PanelRightClose } from '@lucide/vue'
import { AppAlert, AppButton, AppIconButton, AppSelect, AppStatus, AppTabs } from '@/design'
import { algorithmPresentation } from '@/adapters/algorithmPresentation'
import { mapAgentActionPlan } from '@/adapters/assistantOrchestration'
import { mapAssetStatus } from '@/adapters/asset'
import { mapEvidenceForUser } from '@/adapters/evidence'
import { mapTaskStatus } from '@/adapters/taskStatus'
import type { UserSemanticStatus } from '@/domain/status'
import { isSafeEntityId } from '@/router/access'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useContextStore } from '@/stores/context'
import { useConversationStore } from '@/stores/conversation'
import { useWorkspaceStore } from '@/stores/workspace'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'
import { useRouter } from 'vue-router'

const router = useRouter()
const contextStore = useContextStore()
const conversationStore = useConversationStore()
const workspaceStore = useWorkspaceStore()
const { activeConversation } = storeToRefs(conversationStore)
const { closeForViewport } = useContextPanelState()
const activeTab = ref('context')

const latestAssistant = computed(() => [...(activeConversation.value?.messages ?? [])].reverse().find(message => message.role === 'assistant'))
const latestExecution = computed(() => latestAssistant.value?.assistantExecution ?? null)
const latestResult = computed(() => latestAssistant.value?.assistantResult ?? null)
const actionPlan = computed(() => mapAgentActionPlan(latestAssistant.value?.answerResult?.agentPlan, latestExecution.value))
const contextComplete = computed(() => Boolean(contextStore.currentFarm && contextStore.currentField && contextStore.currentSeason))
const evidence = computed(() => (latestAssistant.value?.evidenceList ?? []).map(item => mapEvidenceForUser(item)))
const evidenceCount = computed(() => evidence.value.length + (latestAssistant.value?.webEvidenceResults?.length ?? 0))
const pageLevelCount = computed(() => evidence.value.filter(item => item.capability === 'PAGE_LEVEL').length)
const sourceOnlyCount = computed(() => evidence.value.filter(item => item.capability === 'SOURCE_LEVEL_ONLY').length + (latestAssistant.value?.webEvidenceResults?.length ?? 0))
const assetRows = computed(() => workspaceStore.assets.map(asset => {
  const mapped = mapAssetStatus(asset)
  return { id: mapped.id, name: mapped.name, label: mapped.label, tone: semanticTone(mapped.status), captureDate: asset.capture_date ? new Date(asset.capture_date).toLocaleDateString('zh-CN') : '时间未登记' }
}))
const bandUnresolved = computed(() => workspaceStore.assets.some(asset => /BAND_MAPPING_UNRESOLVED/i.test(`${asset.eligibility_reason} ${asset.status}`)))
const compactStatuses = computed(() => {
  const rows: Array<{ label: string; tone: 'success' | 'warning' }> = []
  const rgbReady = workspaceStore.assets.some(asset => /rgb/i.test(`${asset.sensor_type} ${asset.asset_kind} ${asset.asset_name}`) && mapAssetStatus(asset).status === 'ready')
  if (rgbReady) rows.push({ label: 'RGB 可用', tone: 'success' })
  if (workspaceStore.existingResults.length) rows.push({ label: `已有成果 ${workspaceStore.existingResults.length}`, tone: 'success' })
  if (bandUnresolved.value) rows.push({ label: 'M3M 待确认', tone: 'warning' })
  return rows.slice(0, 3)
})
const recentTask = computed(() => {
  const task = workspaceStore.recentTasks[0]
  if (!task) return null
  const mapped = mapTaskStatus(task.status, task.message)
  return { title: algorithmPresentation(task.algorithm_key || task.algorithm_id).task, status: mapped.status, message: mapped.executionComplete ? '任务执行已经完成；成果是否可读仍以真实匹配结果为准。' : task.message || '任务状态已更新。' }
})
const tabs = computed(() => [
  { id: 'context', label: '上下文' },
  ...(workspaceStore.assets.length || workspaceStore.error ? [{ id: 'data', label: '数据', count: workspaceStore.assets.length }] : []),
  ...(actionPlan.value.visible || latestExecution.value || recentTask.value ? [{ id: 'activity', label: '活动' }] : []),
  ...(latestResult.value || evidenceCount.value ? [{ id: 'output', label: '输出', count: evidenceCount.value || undefined }] : []),
])
watchEffect(() => { if (!tabs.value.some(tab => tab.id === activeTab.value)) activeTab.value = 'context' })

const farmOptions = computed(() => contextStore.authorizedFarms.map(item => ({ value: item.farm_id, label: item.farm_name })))
const fieldOptions = computed(() => contextStore.authorizedFields.filter(item => !contextStore.selection.farmId || item.farm_id === contextStore.selection.farmId).map(item => ({ value: item.field_id, label: item.field_name })))
const seasonOptions = computed(() => contextStore.authorizedSeasons.filter(item => !contextStore.selection.fieldId || item.field_id === contextStore.selection.fieldId).map(item => ({ value: item.season_id, label: item.season_name || `${item.year} ${item.crop}` })))

function semanticTone(status: UserSemanticStatus) { return ({ ready: 'success', working: 'primary', complete: 'success', needs_attention: 'warning', unavailable: 'warning', failed: 'error' } as const)[status] }
function closePanel() { closeForViewport() }
function changeFarm(value: string) { void workspaceStore.changeFarm(value) }
function changeField(value: string) { void workspaceStore.changeField(value) }
function changeSeason(value: string) { void workspaceStore.changeSeason(value) }
function clearSelection() { void workspaceStore.changeFarm('') }
function viewResult(resultId: string) {
  if (!isSafeEntityId(resultId) || !workspaceStore.existingResults.some(item => item.result_id === resultId)) return
  void router.push({ name: ROUTE_NAMES.resultDetail, params: { resultId } })
}
</script>

<style scoped>
.assistant-context-panel { background: var(--v2-color-bg-surface); color: var(--v2-color-text-primary); display: flex; flex-direction: column; min-height: 100%; }
.assistant-context-panel__header { align-items: center; border-bottom: var(--v2-divider); display: flex; justify-content: space-between; padding: var(--v2-space-4) var(--v2-space-5); }
.assistant-context-panel__header > div { display: grid; gap: var(--v2-space-1); }
.assistant-context-panel__header h2 { font: var(--v2-type-section-title); margin: 0; }
.assistant-context-panel :deep(.app-tabs) { padding-inline: var(--v2-space-2); }
.assistant-context-panel__body { display: grid; gap: var(--v2-space-6); padding: var(--v2-space-5); }
.panel-section { display: grid; gap: var(--v2-space-3); }
.panel-section + .panel-section { border-top: var(--v2-divider); padding-top: var(--v2-space-5); }
.panel-section h3 { font: var(--v2-type-label); margin: 0; }
.panel-section p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.scope-list, .output-metrics { display: grid; margin: 0; }
.scope-list > div, .output-metrics > div { align-items: baseline; border-bottom: var(--v2-divider); display: grid; gap: var(--v2-space-3); grid-template-columns: minmax(72px, auto) 1fr; padding: var(--v2-space-3) 0; }
.scope-list dt, .output-metrics dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.scope-list dd, .output-metrics dd { font: var(--v2-type-label); margin: 0; text-align: right; }
.scope-statuses { display: flex; flex-wrap: wrap; gap: var(--v2-space-2); }
.panel-rows { list-style: none; margin: 0; padding: 0; }
.panel-rows li { align-items: center; border-bottom: var(--v2-divider); display: flex; gap: var(--v2-space-2); padding: var(--v2-space-3) 0; }
.panel-rows li > svg { color: var(--v2-color-text-tertiary); flex: 0 0 auto; }
.panel-rows li > span { display: grid; flex: 1; gap: var(--v2-space-1); min-width: 0; }
.panel-rows strong { font: var(--v2-type-label); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.panel-rows small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.plan-list { display: grid; gap: var(--v2-space-3); list-style: none; margin: 0; padding: 0; }
.plan-list li { align-items: center; color: var(--v2-color-text-secondary); display: flex; font: var(--v2-type-body); gap: var(--v2-space-3); }
.plan-list li > span { border: 2px solid var(--v2-color-border-strong); border-radius: var(--v2-radius-pill); height: var(--v2-space-3); width: var(--v2-space-3); }
.plan-list__item--complete > span { background: var(--v2-color-state-success); border-color: var(--v2-color-state-success); }
.plan-list__item--current { color: var(--v2-color-ai-accent) !important; font-weight: 500 !important; }
.plan-list__item--current > span { border-color: var(--v2-color-ai-accent) !important; }
.provenance-summary { color: var(--v2-color-text-secondary); display: grid; font: var(--v2-type-body); gap: var(--v2-space-2); margin: 0; padding-left: var(--v2-space-5); }
</style>
