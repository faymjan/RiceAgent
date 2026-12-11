<template>
  <div class="satellite-workspace professional-tool-workspace" data-tool-archetype="spatial_prescription" data-tool-specialization="satellite" data-context-policy="task-state-only">
    <ProfessionalStageAwareness aria-label="卫星追肥处方工作流进度" :stages="stages" @navigate="focusStage" />
    <ProfessionalWorkbench>
      <ProfessionalWorkbenchSection id="satellite-stage-scope" heading-id="satellite-scope-title" index="01" title="确认生产范围" description="农场和生产季为必选；可按真实作业范围选择田块，也可保持不限定田块。">
        <ContextSelector v-bind="contextProps" @select-farm="emit('selectFarm', $event)" @select-field="emit('selectField', $event)" @select-season="emit('selectSeason', $event)" />
      </ProfessionalWorkbenchSection>

      <ProfessionalWorkbenchSection id="satellite-stage-input" heading-id="satellite-input-title" index="02" title="确认空间输入" description="只确认已登记的 AOI / 卫星覆盖条件；场景与遥感工程资格继续由受控服务核验。" surface="subtle">
        <div class="satellite-source" :class="{ 'satellite-source--confirmed': hasAoi }">
          <div class="satellite-source__summary">
            <span class="satellite-source__icon" aria-hidden="true"><Orbit :size="21" /></span>
            <div>
              <span class="satellite-source__eyebrow">受控空间输入</span>
              <h3>{{ hasAoi ? 'AOI / 卫星覆盖条件已确认' : '等待确认 AOI / 卫星覆盖条件' }}</h3>
              <p>{{ scopeIdentity }}</p>
            </div>
          </div>
          <dl class="satellite-source__facts" aria-label="卫星输入边界">
            <div><dt>空间范围</dt><dd>{{ hasAoi ? '已确认' : '待确认' }}</dd></div>
            <div><dt>场景元数据</dt><dd>本页未提供</dd></div>
            <div><dt>资格判定</dt><dd>受控服务核验</dd></div>
            <div><dt>空间成果</dt><dd>仅在成果页查看</dd></div>
          </dl>
          <SpatialAoiInput :model-value="hasAoi" @update:model-value="emit('aoi', $event)" />
          <p class="satellite-source__boundary"><ShieldCheck :size="15" aria-hidden="true" />确认范围不等于场景质量或执行资格；本页不推断传感器、采集日期、云量或空间成果。</p>
        </div>
      </ProfessionalWorkbenchSection>

      <ProfessionalWorkbenchSection id="satellite-stage-execution" heading-id="satellite-execution-title" index="03" title="设置处方控制并执行" description="使用自动计算或自定义范围约束；通过受控资格检查后才能创建任务。">
        <StandardParameters dose-control :supports-dose-control="true" :mode="doseMode" :minimum="minimum" :maximum="maximum" :error="doseError" @mode="emit('mode', $event)" @minimum="emit('minimum', $event)" @maximum="emit('maximum', $event)" />
        <AppAlert v-if="actionError" tone="error" title="资格检查未完成">{{ actionError }}</AppAlert>
      </ProfessionalWorkbenchSection>

      <SubmitArea execution-bar :ready="canSubmit" :status-title="executionTitle" :summary="executionSummary" :action-label="actionLabel" :can-check="canCheck" :can-submit="canSubmit" :checking="checking" :submitting="submitting" :disabled-reason="preflight" :has-existing-task="hasExistingTask" :has-existing-result="hasExistingResult" :created-task="createdTask" :created-result="createdResult" @check="emit('check')" @submit="emit('submit')" @task="emit('task')" @result="emit('result')" />
    </ProfessionalWorkbench>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Orbit, ShieldCheck } from '@lucide/vue'
import { AppAlert } from '@/design'
import type { DoseControlMode, ExpertEligibilityPresentation } from '@/domain/expert'
import type { Farm, Field, GrowingSeason } from '@/types/imagery'
import ContextSelector from './ContextSelector.vue'
import ProfessionalStageAwareness, { type ProfessionalStage } from './ProfessionalStageAwareness.vue'
import ProfessionalWorkbench from './ProfessionalWorkbench.vue'
import ProfessionalWorkbenchSection from './ProfessionalWorkbenchSection.vue'
import SpatialAoiInput from './SpatialAoiInput.vue'
import StandardParameters from './StandardParameters.vue'
import SubmitArea from './SubmitArea.vue'

const props = withDefaults(defineProps<{ farms: Farm[]; fields: Field[]; seasons: GrowingSeason[]; farmId: string; fieldId: string; seasonId: string; requiresField: boolean; hasAoi: boolean; doseMode: DoseControlMode; minimum: number | null; maximum: number | null; doseError?: string; eligibility?: ExpertEligibilityPresentation | null; preflight?: string; actionError?: string; actionLabel: string; canCheck: boolean; canSubmit: boolean; checking?: boolean; submitting?: boolean; hasExistingTask?: boolean; hasExistingResult?: boolean; createdTask?: boolean; createdResult?: boolean }>(), { doseError: '', eligibility: null, preflight: '', actionError: '', checking: false, submitting: false, hasExistingTask: false, hasExistingResult: false, createdTask: false, createdResult: false })
const emit = defineEmits<{ (event: 'selectFarm', value: string): void; (event: 'selectField', value: string): void; (event: 'selectSeason', value: string): void; (event: 'aoi', value: boolean): void; (event: 'mode', value: DoseControlMode): void; (event: 'minimum', value: string): void; (event: 'maximum', value: string): void; (event: 'check'): void; (event: 'submit'): void; (event: 'task'): void; (event: 'result'): void }>()

const contextProps = computed(() => ({ farms: props.farms, fields: props.fields, seasons: props.seasons, farmId: props.farmId, fieldId: props.fieldId, seasonId: props.seasonId, requiresField: props.requiresField }))
const selectedFarm = computed(() => props.farms.find(item => item.farm_id === props.farmId) ?? null)
const selectedField = computed(() => props.fields.find(item => item.field_id === props.fieldId) ?? null)
const selectedSeason = computed(() => props.seasons.find(item => item.season_id === props.seasonId) ?? null)
const contextReady = computed(() => Boolean(props.farmId && props.seasonId))
const activeStage = computed(() => !contextReady.value ? 1 : !props.hasAoi ? 2 : 3)
const stages = computed<ProfessionalStage[]>(() => [
  { id: 'scope', index: '01', label: '生产范围', target: 'satellite-stage-scope', complete: activeStage.value > 1, current: activeStage.value === 1 },
  { id: 'input', index: '02', label: '空间输入', target: 'satellite-stage-input', complete: activeStage.value > 2, current: activeStage.value === 2 },
  { id: 'execution', index: '03', label: '处方控制与执行', target: 'satellite-stage-execution', complete: false, current: activeStage.value === 3 },
])
const seasonIdentity = computed(() => selectedSeason.value?.season_name || (selectedSeason.value ? `${selectedSeason.value.year} ${selectedSeason.value.crop}` : '待选生产季'))
const scopeIdentity = computed(() => `${selectedFarm.value?.farm_name || '待选农场'} · ${selectedField.value?.field_name || '不限定田块'} · ${seasonIdentity.value}`)
const doseLabel = computed(() => props.doseMode === 'AUTO' ? '自动计算' : props.doseError ? '自定义范围待调整' : '自定义范围')
const executionTitle = computed(() => {
  if (props.checking) return '正在核验卫星处方执行条件'
  if (props.canSubmit) return '当前空间输入可创建卫星追肥处方任务'
  if (props.eligibility?.status === 'working') return '当前范围已有卫星追肥任务'
  if (props.eligibility?.status === 'complete') return '当前范围已有卫星追肥成果'
  if (props.eligibility) return props.eligibility.message
  if (props.actionError) return '资格检查暂未完成'
  if (props.preflight?.includes('服务')) return '卫星追肥服务暂不可用'
  if (!contextReady.value) return '生产范围尚未完整'
  if (!props.hasAoi) return '空间输入尚未确认'
  if (props.doseError) return '处方范围需要调整'
  return '空间输入已确认，等待资格检查'
})
const executionSummary = computed(() => `${scopeIdentity.value} · ${doseLabel.value} · 空间成果仅在真实成果中查看`)

function focusStage(target: string) {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  document.getElementById(target)?.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' })
}
</script>

<style scoped>
.satellite-workspace :deep(.context-selector legend), .satellite-workspace :deep(.standard-parameters legend) { clip: rect(0 0 0 0); clip-path: inset(50%); height: 1px; overflow: hidden; position: absolute; white-space: nowrap; width: 1px; }
.satellite-workspace :deep(.professional-workbench-section) { gap: 10px; padding-block: 12px; }
.satellite-workspace :deep(.context-selector fieldset > p) { display: none; }
.satellite-workspace :deep(.context-selector__grid) { background: transparent; border: 0; border-radius: 0; gap: 12px; padding: 0; }
.satellite-source { align-items: center; background: var(--v2-professional-surface); border: 1px solid var(--v2-professional-divider); border-radius: var(--v2-radius-control); display: grid; gap: 9px 18px; grid-template-columns: minmax(290px, .85fr) minmax(0, 1.15fr); padding: 10px 14px 9px; }
.satellite-source--confirmed { border-color: var(--v2-professional-identity-border); }
.satellite-source__summary { align-items: center; display: grid; gap: 11px; grid-template-columns: auto minmax(0, 1fr); min-width: 0; }
.satellite-source__icon { align-items: center; background: var(--v2-professional-identity-soft); border: 1px solid var(--v2-professional-identity-border); border-radius: 8px; color: var(--v2-professional-identity); display: inline-flex; height: 42px; justify-content: center; width: 42px; }
.satellite-source__eyebrow { color: var(--v2-professional-text-muted); display: block; font-size: 10px; font-weight: 700; letter-spacing: .055em; line-height: 14px; }
.satellite-source h3 { color: var(--v2-professional-heading); font-size: 15px; line-height: 20px; margin: 0; }
.satellite-source__summary p { color: var(--v2-professional-text-secondary); font-size: 11px; line-height: 16px; margin: 1px 0 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.satellite-source__facts { display: grid; gap: 8px; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 0; }
.satellite-source__facts div { border-left: 1px solid var(--v2-professional-divider); display: grid; gap: 2px; min-width: 0; padding-left: 10px; }
.satellite-source__facts dt { color: var(--v2-professional-text-muted); font-size: 10px; font-weight: 650; line-height: 14px; }
.satellite-source__facts dd { color: var(--v2-professional-heading); font-size: 11px; font-weight: 680; line-height: 16px; margin: 0; }
.satellite-source :deep(.aoi-input) { grid-column: 1 / -1; }
.satellite-source :deep(.aoi-input fieldset) { border-top: 1px solid var(--v2-professional-divider); padding-top: 9px; }
.satellite-source :deep(.aoi-input legend) { clip: rect(0 0 0 0); clip-path: inset(50%); height: 1px; overflow: hidden; position: absolute; white-space: nowrap; width: 1px; }
.satellite-source :deep(.aoi-input label) { align-items: center; background: var(--v2-professional-surface-subtle); border: 1px solid var(--v2-professional-divider); border-radius: var(--v2-radius-control); min-height: 42px; padding: 8px 10px; }
.satellite-source :deep(.aoi-input input) { accent-color: var(--v2-professional-accent); height: 18px; margin: 0; width: 18px; }
.satellite-source :deep(.aoi-input strong) { color: var(--v2-professional-heading); font-size: 12px; }
.satellite-source :deep(.aoi-input small) { color: var(--v2-professional-text-muted); font-size: 11px; }
.satellite-source__boundary { align-items: flex-start; color: var(--v2-professional-text-muted); display: flex; font-size: 11px; gap: 6px; grid-column: 1 / -1; line-height: 16px; margin: 0; }
.satellite-source__boundary svg { color: var(--v2-professional-ready-strong); flex: 0 0 auto; margin-top: 1px; }
@media (max-width: 1199px) { .satellite-source { grid-template-columns: minmax(0, 1fr); } .satellite-source__facts div:first-child { border-left: 0; padding-left: 0; } }
@media (max-width: 768px) {
  .satellite-workspace :deep(.context-selector__grid) { grid-template-columns: minmax(0, 1fr); padding: var(--v2-space-3); }
  .satellite-workspace :deep(.context-selector .app-select-wrap), .satellite-workspace :deep(.standard-parameters .app-input-wrap) { min-height: var(--v2-touch-target-min); }
  .satellite-workspace :deep(.context-selector .app-select), .satellite-workspace :deep(.standard-parameters .app-input) { height: calc(var(--v2-touch-target-min) - 2px); }
  .satellite-source { align-items: stretch; padding: 12px; }
  .satellite-source__summary p { overflow: visible; text-overflow: clip; white-space: normal; }
  .satellite-source__facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .satellite-source__facts div:nth-child(odd) { border-left: 0; padding-left: 0; }
  .satellite-source :deep(.aoi-input label) { min-height: var(--v2-touch-target-min); }
}
@media (max-width: 520px) {
  .satellite-workspace :deep(.professional-workbench-section) { gap: 12px; }
  .satellite-source { gap: 12px; padding: 11px; }
  .satellite-source__summary { align-items: flex-start; }
  .satellite-source__facts { gap: 0; grid-template-columns: minmax(0, 1fr); }
  .satellite-source__facts div, .satellite-source__facts div:nth-child(odd) { border-left: 0; border-top: 1px solid var(--v2-professional-divider); padding: 7px 0 6px; }
  .satellite-source__facts div:first-child { border-top: 0; padding-top: 0; }
  .satellite-source :deep(.aoi-input label) { align-items: flex-start; padding: 10px; }
}
</style>
