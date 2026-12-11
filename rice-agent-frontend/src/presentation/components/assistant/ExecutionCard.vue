<template>
  <section class="execution-card" aria-label="当前执行过程" aria-live="polite">
    <header v-if="!execution.toolSelection?.ambiguousCandidates" class="execution-card__header">
      <span class="execution-card__icon" :class="`execution-card__icon--${execution.status}`"><Activity :size="19" aria-hidden="true" /></span>
      <span><strong>{{ execution.title }}</strong><small>{{ execution.message }}</small></span>
      <AppStatus :state="statusTone">{{ execution.statusLabel || statusLabel }}</AppStatus>
    </header>
    <p v-if="execution.requestedRangeKgPerMu" class="execution-card__range">自定义范围：{{ execution.requestedRangeKgPerMu.min }}–{{ execution.requestedRangeKgPerMu.max }} kg/亩</p>
    <ToolSelectionExplanation v-if="execution.toolSelection && !isReuse" :selection="execution.toolSelection" @choose="emit('choose-tool', $event)" />
    <div v-if="isReuse && reusedResultId" class="execution-card__reuse-capsule"><FileCheck2 :size="24" aria-hidden="true" /><div><strong>已有成果 · 已复用</strong><small>没有创建新任务</small><span>{{ reusedResultId }}</span></div><RouterLink :to="`/results/${encodeURIComponent(reusedResultId)}`">查看结果</RouterLink></div>
    <DataReadinessSummary v-if="execution.dataReadiness?.length" title="当前数据条件" :description="execution.status === 'needs_attention' ? '存在需要确认的信息，系统不会在条件不明时继续。' : '以下内容来自当前已确认的数据状态。'" :tone="execution.status === 'needs_attention' ? 'attention' : 'ready'" :items="execution.dataReadiness" />
    <p v-if="m3mBlocked" class="execution-card__safety">影像中的波段顺序尚未得到可信确认。为避免使用错误波段生成处方，系统没有继续执行。</p>
    <ol class="execution-card__stages" aria-label="任务进度">
      <li v-for="stage in execution.stages.slice(0, 5)" :key="stage.id">
        <CheckCircle2 v-if="stage.status === 'complete' || stage.status === 'ready'" :size="17" aria-hidden="true" />
        <LoaderCircle v-else-if="stage.status === 'working'" class="spin" :size="17" aria-hidden="true" />
        <TriangleAlert v-else-if="stage.status === 'needs_attention' || stage.status === 'unavailable'" :size="17" aria-hidden="true" />
        <CircleX v-else :size="17" aria-hidden="true" />
        <span><strong>{{ stage.label }}</strong><small v-if="stage.detail">{{ stage.detail }}</small></span>
      </li>
    </ol>
    <footer class="execution-card__actions">
      <AppButton v-if="execution.status === 'needs_attention'" size="small" variant="secondary" @click="emit('view-data')">查看数据原因</AppButton>
      <AppButton v-if="execution.canRetry" size="small" variant="secondary" @click="emit('retry')">重试</AppButton>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { Activity, FileCheck2, CheckCircle2, CircleX, LoaderCircle, TriangleAlert } from '@lucide/vue'
import { AppButton, AppStatus } from '@/design'
import type { AssistantExecutionPresentation } from '@/domain/assistant'
import ToolSelectionExplanation from './ToolSelectionExplanation.vue'
import DataReadinessSummary from '@/presentation/components/shared/DataReadinessSummary.vue'

const props = defineProps<{ execution: AssistantExecutionPresentation }>()
const emit = defineEmits<{ (event: 'retry'): void; (event: 'view-data'): void; (event: 'choose-tool', toolKey: string): void }>()
const isReuse = computed(() => props.execution.technicalItems.some(item => item.label === 'Decision' && item.value === 'REUSE_EXISTING_RESULT'))
const reusedResultId = computed(() => props.execution.technicalItems.find(item => item.label === 'Result ID')?.value)
const statusTone = computed(() => ({ ready: 'success', working: 'primary', complete: 'success', needs_attention: 'warning', unavailable: 'warning', failed: 'error' } as const)[props.execution.status])
const statusLabel = computed(() => ({ ready: '可以开始', working: '处理中', complete: '执行完成', needs_attention: '需要处理', unavailable: '暂不可用', failed: '失败' })[props.execution.status])
const m3mBlocked = computed(() => props.execution.status === 'needs_attention' && /多光谱|波段|M3M/i.test(`${props.execution.title} ${props.execution.message} ${props.execution.dataReadiness?.map(item => item.value).join(' ') || ''}`))
</script>

<style scoped>
.execution-card { border-top: var(--v2-divider); display: grid; gap: var(--v2-space-4); margin-top: var(--v2-space-4); padding-top: var(--v2-space-4); }
.execution-card__header { align-items: flex-start; display: flex; gap: var(--app-space-3); }
.execution-card__header > span:nth-child(2) { display: grid; flex: 1; gap: var(--app-space-1); }
.execution-card__header strong { font-size: var(--app-type-label-size); }
.execution-card__header small { color: var(--app-color-text-secondary); line-height: var(--app-type-body-line-height); }
.execution-card__icon { align-items: center; background: var(--app-color-ai-subtle); border-radius: var(--app-radius-pill); color: var(--app-color-ai-text); display: inline-flex; flex: 0 0 auto; height: 36px; justify-content: center; width: 36px; }
.execution-card__icon--complete, .execution-card__icon--ready { background: var(--app-color-success-subtle); color: var(--app-color-success); }
.execution-card__icon--needs_attention, .execution-card__icon--unavailable { background: var(--app-color-warning-subtle); color: var(--app-color-warning); }
.execution-card__icon--failed { background: var(--app-color-error-subtle); color: var(--app-color-error); }
.execution-card__range { background: var(--app-color-ai-subtle); border-radius: var(--app-radius-2); color: var(--app-color-ai-text); font-weight: 600; margin: 0; padding: var(--app-space-2) var(--app-space-3); }
.execution-card__safety { background: var(--v2-color-state-warning-soft); border-left: 3px solid var(--v2-color-state-warning); color: var(--v2-color-text-secondary); font: var(--v2-type-body); line-height: var(--v2-type-body-line-height); margin: 0; padding: var(--v2-space-3); }
.execution-card__stages { display: grid; gap: var(--app-space-3); list-style: none; margin: 0; padding: 0; }
.execution-card__stages li { align-items: flex-start; color: var(--app-color-text-secondary); display: flex; gap: var(--app-space-2); }
.execution-card__stages li > svg { color: var(--app-color-success); flex: 0 0 auto; margin-top: var(--app-space-1); }
.execution-card__stages li > span { display: grid; gap: var(--app-space-1); }
.execution-card__stages small { color: var(--app-color-text-muted); }
.execution-card__actions { display: flex; flex-wrap: wrap; gap: var(--app-space-2); }
.spin { animation: execution-spin var(--app-motion-slow) linear infinite; }
@keyframes execution-spin { to { transform: rotate(360deg); } }
</style>

<style scoped>
.execution-card__reuse-capsule { display:flex; align-items:center; gap:14px; border:1px solid #bcdccf; border-left:3px solid #489f83; background:linear-gradient(120deg,#e5f3ea,#edf6f3); border-radius:9px; padding:18px; color:#377f68; }.execution-card__reuse-capsule > svg { flex:0 0 auto; }.execution-card__reuse-capsule > div { flex:1; min-width:0; display:grid; gap:4px; }.execution-card__reuse-capsule small { font-size:12px; color:#557e6f; }.execution-card__reuse-capsule span { font-size:10px; color:#759188; overflow-wrap:anywhere; }.execution-card__reuse-capsule a { background:#ffffffad; border:1px solid #bbd7cc; border-radius:6px; color:#28765e; text-decoration:none; padding:10px 13px; font-size:12px; white-space:nowrap; }
@media(max-width:767px){ .execution-card__reuse-capsule { flex-wrap:wrap; padding:16px 14px; gap:11px; }.execution-card__reuse-capsule a { margin-left:35px; min-height:42px; } }
@media(prefers-reduced-motion:reduce){ .spin { animation:none; } }
</style>
