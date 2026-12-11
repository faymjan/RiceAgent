<template>
  <div class="phenology-workspace professional-tool-workspace" data-tool-archetype="prediction" data-context-policy="task-state-only">
    <ProfessionalStageAwareness aria-label="生育期预测工作流进度" :stages="stages" @navigate="focusStage" />
    <ProfessionalWorkbench>
      <ProfessionalWorkbenchSection id="phenology-stage-scope" heading-id="phenology-scope-title" index="01" title="确认生产范围" description="预测只使用当前账号已授权的农场、田块和生产季。">
        <ContextSelector v-bind="contextProps" @select-farm="emit('selectFarm', $event)" @select-field="emit('selectField', $event)" @select-season="emit('selectSeason', $event)" />
      </ProfessionalWorkbenchSection>

      <ProfessionalWorkbenchSection id="phenology-stage-basis" heading-id="phenology-basis-title" index="02" title="模式与日期" description="使用生产季已登记的模式与日期，执行前由服务器核验。" surface="subtle">
        <div class="phenology-basis" :class="{ 'phenology-basis--empty': !selectedSeason }">
          <div class="phenology-basis__identity">
            <span class="phenology-basis__icon" aria-hidden="true"><CalendarRange :size="21" /></span>
            <div>
              <span class="phenology-basis__eyebrow">已登记时间依据</span>
              <h3>{{ seasonIdentity }}</h3>
              <p>{{ scopeIdentity }}</p>
            </div>
          </div>
          <dl class="phenology-basis__facts" aria-label="已登记生育期预测依据">
            <div><dt>作物</dt><dd>{{ registeredValue(selectedSeason?.crop) }}</dd></div>
            <div><dt>品种</dt><dd>{{ registeredValue(selectedSeason?.variety_name) }}</dd></div>
            <div><dt>播种日期</dt><dd>{{ registeredValue(selectedSeason?.sowing_date) }}</dd></div>
            <div><dt>种植模式</dt><dd>{{ registeredValue(selectedSeason?.cultivation_method) }}</dd></div>
            <div v-if="selectedSeason?.cultivation_method === '机插'"><dt>移栽日期</dt><dd>{{ registeredValue(selectedSeason?.transplanting_date) }}</dd></div>
          </dl>
          <p class="phenology-basis__boundary"><ShieldCheck :size="15" aria-hidden="true" />生育期模型参数集包含模型、地理与管理状态量。既有测试参数待确认/非生产参数，生产预测仍被阻断。</p>
        </div>
      </ProfessionalWorkbenchSection>

      <PhenologyGovernedWorkflow id="phenology-stage-execution" :farm-id="farmId" :field-id="fieldId" :season-id="seasonId" @qualified="workflowQualified = true" />
    </ProfessionalWorkbench>
  </div>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CalendarRange, ShieldCheck } from '@lucide/vue'
import PhenologyGovernedWorkflow from './PhenologyGovernedWorkflow.vue'
import type { ExpertEligibilityPresentation } from '@/domain/expert'
import type { Farm, Field, GrowingSeason } from '@/types/imagery'
import ContextSelector from './ContextSelector.vue'
import ProfessionalStageAwareness, { type ProfessionalStage } from './ProfessionalStageAwareness.vue'
import ProfessionalWorkbench from './ProfessionalWorkbench.vue'
import ProfessionalWorkbenchSection from './ProfessionalWorkbenchSection.vue'
import SubmitArea from './SubmitArea.vue'

const props = withDefaults(defineProps<{ farms: Farm[]; fields: Field[]; seasons: GrowingSeason[]; farmId: string; fieldId: string; seasonId: string; requiresField: boolean; eligibility?: ExpertEligibilityPresentation | null; preflight?: string; actionError?: string; actionLabel: string; canCheck: boolean; canSubmit: boolean; checking?: boolean; submitting?: boolean; hasExistingTask?: boolean; hasExistingResult?: boolean; createdTask?: boolean; createdResult?: boolean }>(), { eligibility: null, preflight: '', actionError: '', checking: false, submitting: false, hasExistingTask: false, hasExistingResult: false, createdTask: false, createdResult: false })
const emit = defineEmits<{ (event: 'selectFarm', value: string): void; (event: 'selectField', value: string): void; (event: 'selectSeason', value: string): void; (event: 'check'): void; (event: 'submit'): void; (event: 'task'): void; (event: 'result'): void }>()

const contextProps = computed(() => ({ farms: props.farms, fields: props.fields, seasons: props.seasons, farmId: props.farmId, fieldId: props.fieldId, seasonId: props.seasonId, requiresField: props.requiresField }))
const selectedFarm = computed(() => props.farms.find(item => item.farm_id === props.farmId) ?? null)
const selectedField = computed(() => props.fields.find(item => item.field_id === props.fieldId) ?? null)
const selectedSeason = computed(() => props.seasons.find(item => item.season_id === props.seasonId) ?? null)
const contextReady = computed(() => Boolean(props.farmId && props.fieldId && props.seasonId))
const workflowQualified = ref(false)
watch(() => [props.farmId,props.fieldId,props.seasonId], () => {workflowQualified.value=false})
const decisionMade = computed(() => workflowQualified.value)
const activeStage = computed(() => !contextReady.value ? 1 : !decisionMade.value ? 2 : 3)
const stages = computed<ProfessionalStage[]>(() => [
  { id: 'scope', index: '01', label: '生产范围', target: 'phenology-stage-scope', complete: activeStage.value > 1, current: activeStage.value === 1 },
  { id: 'basis', index: '02', label: '预测依据', target: 'phenology-stage-basis', complete: activeStage.value > 2, current: activeStage.value === 2 },
  { id: 'execution', index: '03', label: '执行与交接', target: 'phenology-stage-execution', complete: false, current: activeStage.value === 3 },
])
const seasonIdentity = computed(() => selectedSeason.value?.season_name || (selectedSeason.value ? `${selectedSeason.value.year} ${selectedSeason.value.crop}` : '选择生产季后显示预测依据'))
const scopeIdentity = computed(() => {
  if (!selectedFarm.value || !selectedField.value) return '等待确认农场与田块'
  const area = selectedField.value.area_mu == null ? '' : ` · ${selectedField.value.area_mu} 亩`
  return `${selectedFarm.value.farm_name} · ${selectedField.value.field_name}${area}`
})
const executionTitle = computed(() => {
  if (props.checking) return '正在检查生育期预测条件'
  if (props.canSubmit) return '当前生产范围可发起生育期预测'
  if (props.eligibility?.status === 'working') return '当前范围已有生育期预测任务'
  if (props.eligibility?.status === 'complete') return '当前范围已有生育期预测成果'
  if (props.eligibility) return props.eligibility.message
  if (props.actionError) return '资格检查暂未完成'
  if (props.preflight?.includes('服务')) return '生育期预测服务暂不可用'
  if (props.preflight) return '生产范围尚未完整'
  return '预测依据已确认，等待资格检查'
})
const executionSummary = computed(() => `${selectedField.value?.field_name || '待选田块'} · ${seasonIdentity.value} · 预测日期仅在真实成果中显示`)

function registeredValue(value?: string | null) { return value?.trim() || '尚未登记' }
function focusStage(target: string) {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  document.getElementById(target)?.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' })
}
</script>

<style scoped>
.phenology-workspace :deep(.context-selector legend) { clip: rect(0 0 0 0); clip-path: inset(50%); height: 1px; overflow: hidden; position: absolute; white-space: nowrap; width: 1px; }
.phenology-workspace :deep(.context-selector fieldset > p) { display: none; }
.phenology-workspace :deep(.context-selector__grid) { background: transparent; border: 0; border-radius: 0; gap: 12px; padding: 0; }
.phenology-basis { align-items: center; background: var(--v2-professional-surface); border: 1px solid var(--v2-professional-divider); border-radius: var(--v2-radius-control); display: grid; gap: 12px 18px; grid-template-columns: minmax(250px, .78fr) minmax(0, 1.22fr); padding: 12px 14px 10px; }
.phenology-basis--empty { background: var(--v2-professional-surface-subtle); }
.phenology-basis__identity { align-items: center; display: grid; gap: 11px; grid-template-columns: auto minmax(0, 1fr); min-width: 0; }
.phenology-basis__icon { align-items: center; background: var(--v2-professional-identity-soft); border: 1px solid var(--v2-professional-identity-border); border-radius: 8px; color: var(--v2-professional-identity); display: inline-flex; height: 40px; justify-content: center; width: 40px; }
.phenology-basis__eyebrow { color: var(--v2-professional-text-muted); display: block; font-size: 10px; font-weight: 700; letter-spacing: .055em; line-height: 14px; }
.phenology-basis h3 { color: var(--v2-professional-heading); font-size: 15px; line-height: 20px; margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.phenology-basis__identity p { color: var(--v2-professional-text-secondary); font-size: 11px; line-height: 16px; margin: 1px 0 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.phenology-basis__facts { display: grid; gap: 8px; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 0; }
.phenology-basis__facts div { border-left: 1px solid var(--v2-professional-divider); display: grid; gap: 2px; min-width: 0; padding-left: 11px; }
.phenology-basis__facts dt { color: var(--v2-professional-text-muted); font-size: 10px; font-weight: 650; line-height: 14px; }
.phenology-basis__facts dd { color: var(--v2-professional-heading); font-size: 12px; font-weight: 680; line-height: 17px; margin: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.phenology-basis__boundary { align-items: center; border-top: 1px solid var(--v2-professional-divider); color: var(--v2-professional-text-muted); display: flex; font-size: 11px; gap: 6px; grid-column: 1 / -1; line-height: 16px; margin: 0; padding-top: 9px; }
.phenology-basis__boundary svg { color: var(--v2-professional-ready-strong); flex: 0 0 auto; }
@media (max-width: 1199px) { .phenology-basis { align-items: stretch; grid-template-columns: minmax(0, 1fr); } .phenology-basis__facts div:first-child { border-left: 0; padding-left: 0; } }
@media (max-width: 768px) { .phenology-workspace :deep(.app-select-wrap) { min-height: var(--v2-touch-target-min); } .phenology-workspace :deep(.app-select) { height: calc(var(--v2-touch-target-min) - 2px); } .phenology-basis__facts { grid-template-columns: repeat(2, minmax(0, 1fr)); row-gap: 12px; } .phenology-basis__facts div:nth-child(3) { border-left: 0; padding-left: 0; } }
@media (max-width: 520px) { .phenology-basis { gap: 13px; padding: 13px 12px 11px; } .phenology-basis__identity { align-items: start; } .phenology-basis__identity p { overflow-wrap: anywhere; white-space: normal; } .phenology-basis__facts { gap: 0; grid-template-columns: minmax(0, 1fr); } .phenology-basis__facts div, .phenology-basis__facts div:nth-child(3) { align-items: baseline; border-left: 0; border-top: 1px solid var(--v2-professional-divider); display: flex; gap: 12px; justify-content: space-between; padding: 8px 0; } .phenology-basis__facts dd { overflow-wrap: anywhere; text-align: right; white-space: normal; } .phenology-basis__boundary { align-items: flex-start; } }
</style>
