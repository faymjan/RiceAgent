<template>
  <div class="field-overview">
    <section class="field-overview__situation" aria-labelledby="field-summary-title">
      <header>
        <div>
          <span>当前情况</span>
          <h2 id="field-summary-title">围绕 {{ field.name }} 继续工作</h2>
        </div>
        <AppStatus state="success">授权范围已确认</AppStatus>
      </header>
      <p>{{ situationCopy }}</p>
      <div class="field-overview__summary">
        <dl aria-label="当前范围摘要">
          <div><dt>已登记数据</dt><dd>{{ field.assets.length }} 项</dd></div>
          <div><dt>可读成果</dt><dd>{{ field.results.length }} 项</dd></div>
          <div><dt>生产记录</dt><dd>{{ field.records.length }} 项</dd></div>
        </dl>
      </div>
      <div class="field-overview__status-list" aria-label="当前田块状态">
        <AppStatus v-if="readyAssets" state="success">{{ readyAssets }} 项数据可继续使用</AppStatus>
        <AppStatus v-if="blockedAssets" state="warning">{{ blockedAssets }} 项数据需要确认</AppStatus>
        <AppStatus v-if="field.results.length" state="primary">{{ field.results.length }} 项可读成果</AppStatus>
        <AppStatus v-if="!field.assets.length && !field.results.length" state="neutral">等待数据或成果登记</AppStatus>
      </div>
    </section>

    <section aria-labelledby="recent-data-title">
      <header class="field-overview__section-heading">
        <div><h2 id="recent-data-title">最近数据</h2><p>只展示当前授权范围内已登记的数据和状态。</p></div>
        <AppButton size="small" variant="secondary" @click="emit('tab', 'data')">查看全部数据</AppButton>
      </header>
      <AppEmptyState v-if="!recentAssets.length && !field.soil.sampleCount" title="还没有可展示的数据" description="当前田块暂无遥感影像或匹配土壤采样。" />
      <ul v-else class="field-overview__data-list">
        <li v-for="asset in recentAssets" :key="asset.assetId">
          <Satellite :size="19" aria-hidden="true" />
          <span><strong>{{ asset.typeLabel }}</strong><small>{{ formatDate(asset.captureDate) }}</small></span>
          <AppStatus :state="tone(asset.status)">{{ asset.statusLabel }}</AppStatus>
        </li>
        <li v-if="field.soil.sampleCount">
          <FlaskConical :size="19" aria-hidden="true" />
          <span><strong>{{ field.soil.scopeLabel }}</strong><small>{{ field.soil.latestSampleDate ? formatDate(field.soil.latestSampleDate) : `${field.soil.sampleCount} 个采样点` }}</small></span>
          <AppStatus state="neutral">已有数据</AppStatus>
        </li>
      </ul>
    </section>

    <section aria-labelledby="recent-results-title">
      <header class="field-overview__section-heading">
        <div><h2 id="recent-results-title">最近成果</h2><p>成果仅在当前田块、生产季与授权范围匹配时显示。</p></div>
        <AppButton size="small" variant="secondary" @click="emit('tab', 'results')">查看全部成果</AppButton>
      </header>
      <AppEmptyState v-if="!field.results.length" title="还没有可读成果" description="可在智能助手中继续分析当前田块。" />
      <ResultCard v-else :result="field.results[0]" @view="emit('result', $event)" />
    </section>

    <section aria-labelledby="recent-records-title">
      <header class="field-overview__section-heading">
        <div><h2 id="recent-records-title">最近生产记录</h2><p>农事与施肥记录按真实日期合并。</p></div>
        <AppButton size="small" variant="secondary" @click="emit('tab', 'records')">查看全部记录</AppButton>
      </header>
      <AppEmptyState v-if="!field.records.length" title="还没有生产记录" description="当前田块暂无已登记的农事或施肥记录。" />
      <ol v-else class="field-overview__timeline">
        <li v-for="record in field.records.slice(0, 3)" :key="record.recordKey">
          <span aria-hidden="true" />
          <div><strong>{{ formatDate(record.date) }} · {{ record.title }}</strong><p>{{ record.kindLabel }}<template v-if="record.unitText"> · {{ record.unitText }}</template></p></div>
        </li>
      </ol>
    </section>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { FlaskConical, Satellite } from '@lucide/vue'
import { AppButton, AppEmptyState, AppStatus } from '@/design'
import type { AuthorizedFieldPresentation } from '@/domain/farm'
import type { UserSemanticStatus } from '@/domain/status'
import ResultCard from '@/presentation/components/results/ResultCard.vue'

const props = defineProps<{ field: AuthorizedFieldPresentation }>()
const emit = defineEmits<{ (event: 'tab', tab: 'data' | 'records' | 'results'): void; (event: 'result', resultId: string): void }>()
const recentAssets = computed(() => props.field.assets.slice(0, 3))
const readyAssets = computed(() => props.field.assets.filter(asset => asset.status === 'ready').length)
const blockedAssets = computed(() => props.field.assets.filter(asset => asset.status === 'needs_attention' || asset.status === 'unavailable').length)
const situationCopy = computed(() => {
  if (props.field.results.length) return `当前田块已有 ${props.field.results.length} 项可读成果；可结合已登记数据继续查看或发起协作。`
  if (props.field.assets.length) return `当前田块已登记 ${props.field.assets.length} 项数据；可先查看状态，再决定下一步。`
  return '当前尚未登记可用于查看的数据或成果；页面不会补造分析结论。'
})
function formatDate(value: string) { return value ? value.slice(0, 10) : '日期未登记' }
function tone(status: UserSemanticStatus) { return status === 'ready' ? 'success' : status === 'failed' ? 'error' : 'warning' }
</script>

<style scoped>
.field-overview, .field-overview section { display: grid; gap: var(--v2-space-4); }
.field-overview { gap: var(--v2-space-8); }
.field-overview__situation { background: var(--v2-color-bg-surface-secondary); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); gap: var(--v2-space-4) !important; padding: var(--v2-space-5); }
.field-overview__situation header, .field-overview__section-heading { align-items: flex-start; display: flex; gap: var(--v2-space-4); justify-content: space-between; }
.field-overview__situation header span { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.field-overview h2 { font: var(--v2-type-section-heading); margin: 0; }
.field-overview p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.field-overview__status-list { display: flex; flex-wrap: wrap; gap: var(--v2-space-2); }
.field-overview__summary dl { display: flex; flex-wrap: wrap; gap: var(--v2-space-5); margin: 0; }
.field-overview__summary dl div { display: grid; gap: var(--v2-space-1); }
.field-overview dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.field-overview dd { font: var(--v2-type-label); margin: var(--v2-space-1) 0 0; }
.field-overview > section:not(.field-overview__situation) { border-top: 3px solid var(--v2-color-navigation-surface-strong); padding-top: var(--v2-space-5); }.field-overview__data-list, .field-overview__timeline { background: color-mix(in srgb, var(--v2-color-interactive-surface) 62%, transparent); border-radius: var(--v2-radius-control); list-style: none; margin: 0; padding: 0 var(--v2-space-4); }
.field-overview__data-list li { align-items: center; border-bottom: var(--v2-divider); display: flex; gap: var(--v2-space-3); padding: var(--v2-space-3) 0; }.field-overview__data-list li:last-child { border-bottom: 0; }
.field-overview__data-list li > svg { color: var(--v2-color-text-tertiary); flex: 0 0 auto; }
.field-overview__data-list li > span { display: grid; flex: 1; gap: var(--v2-space-1); min-width: 0; }
.field-overview__data-list strong { font: var(--v2-type-label); }
.field-overview__data-list small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.field-overview__timeline li { display: grid; gap: var(--v2-space-3); grid-template-columns: auto minmax(0, 1fr); padding: var(--v2-space-3) 0; }
.field-overview__timeline li > span { background: var(--v2-color-border-strong); border-radius: var(--v2-radius-pill); height: var(--v2-space-2); margin-top: var(--v2-space-2); width: var(--v2-space-2); }

@media (max-width: 767px) {
  .field-overview { gap: var(--v2-space-6); }
  .field-overview__situation { padding: var(--v2-space-4); }
  .field-overview__situation header, .field-overview__section-heading { flex-direction: column; }
}
</style>
