<template>
  <section class="production-context-panel" aria-labelledby="production-context-title">
    <header class="production-context-panel__header">
      <div>
        <span>生产工作支持</span>
        <h2 id="production-context-title">当前田块上下文</h2>
      </div>
      <AppIconButton label="收起上下文面板" variant="ghost" size="small" aria-expanded="true" @click="closeForViewport">
        <PanelRightClose :size="18" aria-hidden="true" />
      </AppIconButton>
    </header>

    <AppTabs v-model="activeTab" :items="tabs" label="生产上下文" id-prefix="production-context" />

    <div v-if="activeTab === 'context'" id="production-context-panel-context" class="production-context-panel__body" role="tabpanel" aria-labelledby="production-context-tab-context">
      <section class="panel-section">
        <h3>生产范围</h3>
        <dl class="scope-list">
          <div><dt>农场</dt><dd>{{ contextStore.currentFarm?.farm_name || '未选择' }}</dd></div>
          <div><dt>田块</dt><dd>{{ contextStore.currentField?.field_name || '未选择' }}</dd></div>
          <div><dt>生产季</dt><dd>{{ contextStore.currentSeason?.season_name || '未选择，不会自动猜测' }}</dd></div>
        </dl>
        <AppStatus :state="scopeStatus.tone">{{ scopeStatus.label }}</AppStatus>
      </section>

      <section v-if="farmOptions.length" class="panel-section">
        <h3>切换范围</h3>
        <p>仅显示当前账号已经获授权的生产对象；进入田块后才确认路由上下文。</p>
        <AppSelect :model-value="contextStore.selection.farmId" label="农场" placeholder="选择农场" :options="farmOptions" @update:model-value="changeFarm" />
        <AppSelect :model-value="contextStore.selection.fieldId" label="田块" placeholder="选择田块" :options="fieldOptions" :disabled="!contextStore.selection.farmId" @update:model-value="changeField" />
        <AppSelect :model-value="contextStore.selection.seasonId" label="生产季" placeholder="选择生产季" :options="seasonOptions" :disabled="!contextStore.selection.fieldId" @update:model-value="changeSeason" />
        <AppButton v-if="contextStore.selection.farmId" size="small" variant="ghost" @click="clearSelection">清除当前选择</AppButton>
      </section>

      <section v-else class="panel-section">
        <h3>选择生产对象</h3>
        <p>从生产列表进入田块后，系统会先完成授权解析，再在这里显示已确认范围。</p>
      </section>
    </div>

    <div v-else-if="activeTab === 'data'" id="production-context-panel-data" class="production-context-panel__body" role="tabpanel" aria-labelledby="production-context-tab-data">
      <section class="panel-section">
        <h3>当前田块数据</h3>
        <ul class="panel-rows">
          <li v-for="asset in assetRows.slice(0, 5)" :key="asset.id">
            <Database :size="17" aria-hidden="true" />
            <span><strong>{{ asset.name }}</strong><small>{{ asset.captureDate }}</small></span>
            <AppStatus :state="asset.tone">{{ asset.label }}</AppStatus>
          </li>
        </ul>
        <AppButton size="small" variant="secondary" @click="openFieldSection('data')">查看田块数据</AppButton>
      </section>
      <AppAlert v-if="bandUnresolved" tone="warning" title="波段信息需要确认">波段对应关系尚未确认，当前不能用于多光谱处方分析。系统不会根据文件名或内容猜测波段。</AppAlert>
    </div>

    <div v-else-if="activeTab === 'activity'" id="production-context-panel-activity" class="production-context-panel__body" role="tabpanel" aria-labelledby="production-context-tab-activity">
      <section class="panel-section">
        <h3>相关分析活动</h3>
        <ul class="panel-rows">
          <li v-for="task in taskRows.slice(0, 4)" :key="task.id">
            <Activity :size="17" aria-hidden="true" />
            <span><strong>{{ task.title }}</strong><small>{{ task.message }}</small></span>
            <AppStatus :state="task.tone">{{ task.label }}</AppStatus>
          </li>
        </ul>
      </section>
    </div>

    <div v-else id="production-context-panel-output" class="production-context-panel__body" role="tabpanel" aria-labelledby="production-context-tab-output">
      <section class="panel-section">
        <h3>田块相关成果</h3>
        <div class="output-summary">
          <FileCheck2 :size="20" aria-hidden="true" />
          <p>当前授权目录登记了 {{ workspaceStore.existingResults.length }} 项相关成果。完整可读性仍由田块成果解析流程确认。</p>
        </div>
        <AppButton size="small" variant="secondary" @click="openFieldSection('results')">查看相关分析</AppButton>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Activity, Database, FileCheck2, PanelRightClose } from '@lucide/vue'
import { AppAlert, AppButton, AppIconButton, AppSelect, AppStatus, AppTabs } from '@/design'
import { algorithmPresentation } from '@/adapters/algorithmPresentation'
import { mapAssetStatus } from '@/adapters/asset'
import { mapTaskStatus } from '@/adapters/taskStatus'
import type { UserSemanticStatus } from '@/domain/status'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useContextStore } from '@/stores/context'
import { useWorkspaceStore } from '@/stores/workspace'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'

const route = useRoute()
const router = useRouter()
const contextStore = useContextStore()
const workspaceStore = useWorkspaceStore()
const { closeForViewport } = useContextPanelState()
const activeTab = ref('context')

const catalogScoped = computed(() => Boolean(
  contextStore.currentField
  && workspaceStore.catalog.fields.some(item => item.field_id === contextStore.currentField?.field_id),
))
const farmOptions = computed(() => contextStore.authorizedFarms.map(item => ({ value: item.farm_id, label: item.farm_name })))
const fieldOptions = computed(() => contextStore.authorizedFields
  .filter(item => !contextStore.selection.farmId || item.farm_id === contextStore.selection.farmId)
  .map(item => ({ value: item.field_id, label: item.field_name })))
const seasonOptions = computed(() => contextStore.authorizedSeasons
  .filter(item => !contextStore.selection.fieldId || item.field_id === contextStore.selection.fieldId)
  .map(item => ({ value: item.season_id, label: item.season_name || `${item.year} ${item.crop}` })))
const scopeStatus = computed(() => {
  if (contextStore.currentFarm && contextStore.currentField && contextStore.currentSeason) return { tone: 'success' as const, label: '生产范围已完整确认' }
  if (contextStore.currentFarm && contextStore.currentField) return { tone: 'warning' as const, label: '田块已确认，生产季未选择' }
  return { tone: 'neutral' as const, label: '尚未确认田块范围' }
})
const assetRows = computed(() => catalogScoped.value ? workspaceStore.assets.map(asset => {
  const mapped = mapAssetStatus(asset)
  return {
    id: mapped.id,
    name: mapped.name,
    label: mapped.label,
    tone: semanticTone(mapped.status),
    captureDate: asset.capture_date ? new Date(asset.capture_date).toLocaleDateString('zh-CN') : '时间未登记',
  }
}) : [])
const taskRows = computed(() => catalogScoped.value ? workspaceStore.recentTasks.map(task => {
  const mapped = mapTaskStatus(task.status, task.message)
  return {
    id: task.task_id,
    title: algorithmPresentation(task.algorithm_key || task.algorithm_id).task,
    label: semanticLabel(mapped.status),
    tone: semanticTone(mapped.status),
    message: mapped.executionComplete ? '执行已完成，成果可读性仍需独立确认。' : task.message || '任务状态已更新。',
  }
}) : [])
const bandUnresolved = computed(() => catalogScoped.value && workspaceStore.assets.some(asset => /BAND_MAPPING_UNRESOLVED/i.test(`${asset.eligibility_reason} ${asset.status}`)))
const tabs = computed(() => [
  { id: 'context', label: '上下文' },
  ...(assetRows.value.length ? [{ id: 'data', label: '数据', count: assetRows.value.length }] : []),
  ...(taskRows.value.length ? [{ id: 'activity', label: '活动', count: taskRows.value.length }] : []),
  ...(catalogScoped.value && workspaceStore.existingResults.length ? [{ id: 'output', label: '输出', count: workspaceStore.existingResults.length }] : []),
])

watchEffect(() => { if (!tabs.value.some(tab => tab.id === activeTab.value)) activeTab.value = 'context' })
watch([() => route.query.tab, () => assetRows.value.length], ([routeTab, assetCount]) => {
  if (route.name === ROUTE_NAMES.fieldDetail && routeTab === 'data' && assetCount) activeTab.value = 'data'
}, { immediate: true })

function semanticTone(status: UserSemanticStatus) {
  return ({ ready: 'success', working: 'primary', complete: 'success', needs_attention: 'warning', unavailable: 'warning', failed: 'error' } as const)[status]
}
function semanticLabel(status: UserSemanticStatus) {
  return ({ ready: '可用', working: '处理中', complete: '执行完成', needs_attention: '需要处理', unavailable: '暂不可用', failed: '未完成' } as const)[status]
}
function changeFarm(value: string) {
  if (!contextStore.selectFarm(value)) return
  workspaceStore.invalidateContextScope()
  if (route.name === ROUTE_NAMES.fieldDetail) void router.push({ name: ROUTE_NAMES.farms })
}
function changeField(value: string) {
  const field = contextStore.authorizedFields.find(item => item.field_id === value && (!contextStore.selection.farmId || item.farm_id === contextStore.selection.farmId))
  if (!field) return
  void router.push({ name: ROUTE_NAMES.fieldDetail, params: { fieldId: field.field_id } })
}
function changeSeason(value: string) {
  if (route.name !== ROUTE_NAMES.fieldDetail || contextStore.currentField?.field_id !== route.params.fieldId) return
  contextStore.selectSeason(value)
}
function clearSelection() {
  contextStore.selectFarm('')
  workspaceStore.invalidateContextScope()
  if (route.name === ROUTE_NAMES.fieldDetail) void router.push({ name: ROUTE_NAMES.farms })
}
function openFieldSection(tab: 'data' | 'results') {
  const fieldId = contextStore.currentField?.field_id
  if (!fieldId || !contextStore.authorizedFields.some(item => item.field_id === fieldId)) return
  void router.push({ name: ROUTE_NAMES.fieldDetail, params: { fieldId }, query: { tab } })
  closeForViewport()
}
</script>

<style scoped>
.production-context-panel { background: var(--v2-color-bg-surface); color: var(--v2-color-text-primary); display: flex; flex-direction: column; min-height: 100%; }
.production-context-panel__header { align-items: center; border-bottom: var(--v2-divider); display: flex; justify-content: space-between; padding: var(--v2-space-4) var(--v2-space-5); }
.production-context-panel__header > div { display: grid; gap: var(--v2-space-1); }
.production-context-panel__header span { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.production-context-panel__header h2 { font: var(--v2-type-section-title); margin: 0; }
.production-context-panel :deep(.app-tabs) { padding-inline: var(--v2-space-2); }
.production-context-panel__body { display: grid; gap: var(--v2-space-6); padding: var(--v2-space-5); }
.panel-section { display: grid; gap: var(--v2-space-3); }
.panel-section + .panel-section { border-top: var(--v2-divider); padding-top: var(--v2-space-5); }
.panel-section h3 { font: var(--v2-type-label); margin: 0; }
.panel-section p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.scope-list { display: grid; margin: 0; }
.scope-list > div { align-items: baseline; border-bottom: var(--v2-divider); display: grid; gap: var(--v2-space-3); grid-template-columns: minmax(72px, auto) 1fr; padding: var(--v2-space-3) 0; }
.scope-list dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.scope-list dd { font: var(--v2-type-label); margin: 0; text-align: right; }
.panel-rows { list-style: none; margin: 0; padding: 0; }
.panel-rows li { align-items: center; border-bottom: var(--v2-divider); display: flex; gap: var(--v2-space-2); padding: var(--v2-space-3) 0; }
.panel-rows li > svg { color: var(--v2-color-text-tertiary); flex: 0 0 auto; }
.panel-rows li > span { display: grid; flex: 1; gap: var(--v2-space-1); min-width: 0; }
.panel-rows strong { font: var(--v2-type-label); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.panel-rows small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.output-summary { align-items: flex-start; display: flex; gap: var(--v2-space-3); }
.output-summary svg { color: var(--v2-color-brand-primary); flex: 0 0 auto; }
</style>
