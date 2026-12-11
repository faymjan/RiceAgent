<template>
  <section class="analysis-context-panel" aria-labelledby="analysis-context-title">
    <header><div><span>成果与任务</span><h2 id="analysis-context-title">当前上下文</h2></div><AppIconButton label="关闭上下文面板" @click="closeForViewport"><PanelRightClose :size="18" /></AppIconButton></header>
    <AppTabs v-model="activeTab" :items="tabs" label="分析上下文分区" id-prefix="analysis-context" />

    <div v-if="activeTab === 'context'" id="analysis-context-panel-context" class="analysis-context-panel__body" role="tabpanel" aria-labelledby="analysis-context-tab-context">
      <section><h3>生产范围</h3><ul><li v-for="item in projection.scope" :key="item">{{ item }}</li></ul></section>
      <p>此处只呈现当前授权范围内的对象信息。</p>
    </div>
    <div v-else-if="activeTab === 'data'" id="analysis-context-panel-data" class="analysis-context-panel__body" role="tabpanel" aria-labelledby="analysis-context-tab-data">
      <section><h3>真实输入摘要</h3><ul><li v-for="item in projection.inputSummary" :key="item">{{ item }}</li></ul></section>
      <section v-if="projection.spatial?.summaryMetrics?.length"><h3>处方</h3><ul class="analysis-context-panel__metrics"><li v-for="metric in projection.spatial.summaryMetrics" :key="metric">{{ metric }}</li></ul></section>
      <section v-if="projection.spatial"><h3>图例与空间数据</h3><ul class="analysis-context-panel__legend"><li v-for="entry in projection.spatial.legendEntries" :key="entry">{{ entry }}</li></ul><dl><div><dt>数据</dt><dd>{{ projection.spatial.activeLayer }}</dd></div><div><dt>可视状态</dt><dd>{{ projection.spatial.renderabilityLabel }}</dd></div><div><dt>空间参考</dt><dd>{{ projection.spatial.spatialReferenceLabel }}</dd></div><div><dt>成果范围</dt><dd>{{ projection.spatial.extentLabel }}</dd></div><div v-if="projection.spatial.unit"><dt>单位</dt><dd>{{ projection.spatial.unit }}</dd></div></dl></section>
    </div>
    <div v-else-if="activeTab === 'activity'" id="analysis-context-panel-activity" class="analysis-context-panel__body" role="tabpanel" aria-labelledby="analysis-context-tab-activity">
      <section v-if="projection.activity"><h3>当前活动</h3><AppStatus :state="projection.activity.tone">{{ projection.activity.label }}</AppStatus><p>{{ projection.activity.message }}</p><div v-if="projection.activity.progress !== undefined" class="analysis-context-panel__progress" role="progressbar" :aria-valuenow="projection.activity.progress" aria-valuemin="0" aria-valuemax="100"><span :style="{ width: `${projection.activity.progress}%` }" /></div></section>
      <p v-else>当前列表没有可汇总的活动状态。</p>
    </div>
    <div v-else id="analysis-context-panel-output" class="analysis-context-panel__body" role="tabpanel" aria-labelledby="analysis-context-tab-output">
      <section v-if="projection.output"><h3>成果状态</h3><AppStatus :state="projection.output.tone">{{ projection.output.label }}</AppStatus><EvidenceSummary :evidence="projection.output.evidence" /><dl><div><dt>文件</dt><dd>{{ projection.output.artifactCount }} 个</dd></div><div v-if="projection.output.recommendedArtifactName"><dt>推荐文件</dt><dd>{{ projection.output.recommendedArtifactName }}</dd></div></dl></section>
      <p v-else>当前活动尚无可读取的成果。</p>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { PanelRightClose } from '@lucide/vue'
import { AppIconButton, AppStatus, AppTabs } from '@/design'
import { useContextPanelState } from '@/presentation/composables/useContextPanelState'
import { useAnalysisContextProjectionReader } from '@/presentation/services/analysisContextProjection'
import EvidenceSummary from '@/presentation/components/evidence/EvidenceSummary.vue'
const projection = useAnalysisContextProjectionReader()
const { closeForViewport } = useContextPanelState()
const activeTab = ref<'context' | 'data' | 'activity' | 'output'>('activity')
const tabs = computed(() => [
  ...(projection.value.scope.length ? [{ id: 'context', label: '上下文' }] : []),
  ...(projection.value.inputSummary.length || projection.value.spatial ? [{ id: 'data', label: '数据' }] : []),
  ...(projection.value.activity ? [{ id: 'activity', label: '活动' }] : []),
  ...(projection.value.output ? [{ id: 'output', label: '成果' }] : []),
])
watch([() => projection.value.mode, tabs], ([mode, available]) => {
  const ids = available.map(item => item.id)
  activeTab.value = projection.value.spatial && ids.includes('data') ? 'data' : ids.includes(mode) ? mode : ids[0] as typeof activeTab.value || 'activity'
}, { immediate: true })
</script>

<style scoped>
.analysis-context-panel { background: linear-gradient(180deg, var(--v2-color-navigation-surface), var(--v2-color-bg-surface)); color: var(--v2-color-text-primary); display: flex; flex-direction: column; min-height: 100%; }
.analysis-context-panel > header { align-items: center; border-bottom: var(--v2-divider); display: flex; justify-content: space-between; padding: var(--v2-space-4) var(--v2-space-5); }
.analysis-context-panel > header > div { display: grid; gap: var(--v2-space-1); }.analysis-context-panel > header span { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }.analysis-context-panel h2 { font: var(--v2-type-section-title); margin: 0; }
.analysis-context-panel :deep(.app-tabs) { padding-inline: var(--v2-space-2); }
.analysis-context-panel__body { display: grid; gap: var(--v2-space-6); padding: var(--v2-space-5); }
.analysis-context-panel__body section { background: color-mix(in srgb, var(--v2-color-interactive-surface) 72%, transparent); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); display: grid; gap: var(--v2-space-3); padding: var(--v2-space-4); }.analysis-context-panel h3 { font: var(--v2-type-group-title); margin: 0; }
.analysis-context-panel p, .analysis-context-panel li, .analysis-context-panel dt, .analysis-context-panel dd { font: var(--v2-type-body); }.analysis-context-panel p { color: var(--v2-color-text-secondary); margin: 0; }.analysis-context-panel ul { display: grid; gap: var(--v2-space-2); margin: 0; padding-left: var(--v2-space-5); }
.analysis-context-panel__metrics { list-style: none; padding-left: 0 !important; }.analysis-context-panel__metrics li { border-bottom: var(--v2-divider); font-weight: 600; padding-bottom: var(--v2-space-2); }.analysis-context-panel__legend { color: var(--v2-color-text-secondary); }
.analysis-context-panel dl { display: grid; gap: var(--v2-space-2); margin: 0; }.analysis-context-panel dl > div { display: grid; gap: var(--v2-space-2); grid-template-columns: minmax(88px, .36fr) minmax(0, 1fr); }.analysis-context-panel dt { color: var(--v2-color-text-secondary); }.analysis-context-panel dd { margin: 0; overflow-wrap: anywhere; }
.analysis-context-panel__progress { background: var(--v2-color-bg-surface-secondary); border-radius: var(--v2-radius-pill); height: var(--v2-space-2); overflow: hidden; }.analysis-context-panel__progress span { background: var(--v2-color-brand-primary); display: block; height: 100%; }
</style>
