<template>
  <div class="professional-tool" :class="{ 'professional-tool--workbench': usesProfessionalWorkbench }" :data-tool-key="state.config.value.key">
    <nav v-if="usesProfessionalWorkbench" class="professional-breadcrumb" aria-label="工具层级">
      <RouterLink :to="returnTarget"><ArrowLeft :size="15" aria-hidden="true" />{{ returnLabel }}</RouterLink><ChevronRight :size="14" aria-hidden="true" /><span>{{ applicationIdentity.category }}</span><ChevronRight :size="14" aria-hidden="true" /><strong>{{ applicationIdentity.shortTitle }}</strong>
    </nav>
    <nav v-else aria-label="工具导航"><RouterLink :to="returnTarget"><ArrowLeft :size="16" aria-hidden="true" />{{ returnLabel }}</RouterLink><span>{{ state.config.value.workflowLabel }}工作区</span></nav>

    <ProfessionalApplicationHeader v-if="usesProfessionalWorkbench" :eyebrow="applicationIdentity.eyebrow" :title="state.config.value.title" :description="state.config.value.purpose" :readiness-title="isCultivation ? '草稿与逐田预检' : '按当前输入核验'" readiness-tone="neutral">
      <template #icon><Sprout v-if="isCultivation" :size="23" /><CalendarRange v-else-if="isPhenology" :size="23" /><SatelliteIcon v-else-if="isSatellite" :size="23" /><Layers3 v-else-if="isMultispectral" :size="23" /><ScanLine v-else :size="23" /></template>
      <template #status><span class="pw-muted">运行环境：提交时核对</span></template>
    </ProfessionalApplicationHeader>
    <ToolHeader v-else :config="state.config.value" :loading="state.healthLoading.value" :availability="state.availability.value" :readiness-message="headerReadiness.message" :readiness-description="headerReadiness.description" :blocked="headerReadiness.blocked" />
    <AppAlert v-if="state.workspace.error" tone="error" :title="workspaceErrorTitle">{{ state.workspace.error }}</AppAlert>

    <SatelliteWorkspace v-if="isSatellite" />
    <SpatialSafeWorkspace v-else-if="!isCultivation && !isPhenology" :key="toolKey" :tool-key="toolKey" />
    <form v-else class="professional-tool__workflow" @submit.prevent="state.checkEligibility">
      <CultivationProfessionalWorkbench
        v-if="isCultivation"
        v-bind="cultivationProps"
        @select-farm="state.selectFarm"
        @select-season="state.selectSeason"
        @mode="state.setCultivationMode"
        @toggle-field="state.toggleCultivationField"
        @bind-sample="state.bindCultivationSample"
        @input="state.setCultivationInput"
        @check="state.checkEligibility"
        @source-changed="state.cultivationSourceChanged"
        @submit="state.submit"
        @task="state.openExistingTask"
        @result="state.openExistingResult"
      />
      <PhenologyProfessionalWorkbench v-else-if="isPhenology" v-bind="phenologyProps" @select-farm="state.selectFarm" @select-field="state.selectField" @select-season="state.selectSeason" @check="state.checkEligibility" @submit="state.submit" @task="state.openExistingTask" @result="state.openExistingResult" />
      <SatelliteProfessionalWorkbench v-else-if="isSatellite" v-bind="satelliteProps" @select-farm="state.selectFarm" @select-field="state.selectField" @select-season="state.selectSeason" @aoi="state.setAoi" @mode="state.setDoseMode" @minimum="state.setMinimum" @maximum="state.setMaximum" @check="state.checkEligibility" @submit="state.submit" @task="state.openExistingTask" @result="state.openExistingResult" />
      <PlanningToolWorkflow v-else-if="state.config.value.archetype === 'planning'">
        <template #context><ContextSelector v-bind="contextProps" @select-farm="state.selectFarm" @select-field="state.selectField" @select-season="state.selectSeason" /></template>
        <template #readiness><DataReadinessSummary :title="readinessTitle" :description="readinessDescription" :tone="readinessTone" :items="readinessItems" /><EligibilitySummary v-bind="eligibilityProps" /></template>
        <template #action><SubmitArea v-bind="submitProps" @check="state.checkEligibility" @submit="state.submit" @task="state.openExistingTask" @result="state.openExistingResult" /></template>
      </PlanningToolWorkflow>
      <div v-else-if="usesProfessionalWorkbench" class="professional-tool-workspace" data-tool-archetype="spatial_prescription" data-context-policy="task-state-only">
        <ProfessionalStageAwareness aria-label="处方配置进度" :stages="professionalStages" @navigate="focusStage" />
        <ProfessionalWorkbench>
          <ProfessionalWorkbenchSection id="professional-stage-scope" heading-id="professional-scope-title" index="01" title="确认生产范围" description="任务只使用当前账号授权的真实生产对象。"><ContextSelector v-bind="contextProps" @select-farm="state.selectFarm" @select-field="state.selectField" @select-season="state.selectSeason" /></ProfessionalWorkbenchSection>
          <ProfessionalWorkbenchSection id="professional-stage-asset" heading-id="professional-asset-title" index="02" :title="isMultispectral ? '选择多光谱影像并核对资格' : '选择分析影像'" :description="isMultispectral ? '影像已选择不代表波段信息已经可信确认，也不代表当前允许执行。' : '使用已登记的 RGB 正射影像作为本次处方输入。'">
            <InputAssetSelector v-if="state.config.value.assetModality" compact-status :assets="state.assetOptions.value" :selected-id="state.selectedAssetId.value" @select="state.selectAsset">
              <template v-if="isMultispectral" #selected-status="{ selected }">
                <div class="m3m-qualification" :class="{ 'm3m-qualification--blocked': m3mBlocked, 'm3m-qualification--ready': m3mBandConfirmed }">
                  <div class="m3m-qualification__summary"><span class="m3m-qualification__icon" aria-hidden="true"><ShieldAlert v-if="m3mBlocked" :size="20" /><ShieldCheck v-else :size="20" /></span><div><span class="m3m-qualification__asset">{{ selected.name }} · {{ selected.sensorLabel }}</span><h3>{{ m3mQualificationTitle }}</h3><p>{{ m3mQualificationDescription }}</p></div></div>
                  <dl class="m3m-qualification__facts">
                    <div class="is-ready"><dt>影像资产</dt><dd>已选择</dd></div>
                    <div :class="{ 'is-ready': m3mBandConfirmed, 'is-blocked': m3mBlocked }"><dt>波段信息</dt><dd>{{ m3mBandConfirmed ? '可信确认' : m3mBlocked ? '尚未确认' : '等待核对' }}</dd></div>
                    <div :class="{ 'is-ready': Boolean(state.availability.value?.available) }"><dt>模型服务</dt><dd>{{ state.availability.value?.available ? '服务正常' : state.healthLoading.value ? '正在检查' : '暂不可用' }}</dd></div>
                    <div :class="{ 'is-ready': Boolean(state.eligibility.value?.canSubmit), 'is-blocked': m3mBlocked }"><dt>执行准备</dt><dd>{{ state.eligibility.value?.canSubmit ? '允许执行' : m3mBlocked ? '已阻断' : '等待检查' }}</dd></div>
                  </dl>
                </div>
              </template>
            </InputAssetSelector>
          </ProfessionalWorkbenchSection>
          <ProfessionalWorkbenchSection id="professional-stage-parameters" heading-id="professional-parameters-title" index="03" title="设置处方控制" :description="isMultispectral ? '可预先选择用量方式；此设置不会绕过多光谱数据资格。' : '选择受控自动计算，或限定允许的追肥用量范围。'" surface="subtle"><StandardParameters dose-control :supports-dose-control="state.config.value.supportsDoseControl" :mode="state.doseMode.value" :minimum="state.minimumRate.value" :maximum="state.maximumRate.value" :error="state.doseError.value" @mode="state.setDoseMode" @minimum="state.setMinimum" @maximum="state.setMaximum" /></ProfessionalWorkbenchSection>
          <SubmitArea execution-bar :ready="Boolean(state.eligibility.value?.canSubmit)" :status-title="executionStatusTitle" :summary="executionSummary" v-bind="submitProps" :disabled-reason="state.doseError.value ? '' : disabledReason" @check="state.checkEligibility" @submit="state.submit" @task="state.openExistingTask" @result="state.openExistingResult" />
        </ProfessionalWorkbench>
      </div>

      <SpatialPrescriptionWorkflow v-else>
        <template #context><ContextSelector v-bind="contextProps" @select-farm="state.selectFarm" @select-field="state.selectField" @select-season="state.selectSeason" /></template>
        <template #input><InputAssetSelector v-if="state.config.value.assetModality" :assets="state.assetOptions.value" :selected-id="state.selectedAssetId.value" @select="state.selectAsset" /><SpatialAoiInput v-if="state.config.value.requiresAoi" :model-value="state.hasAoi.value" @update:model-value="state.setAoi" /></template>
        <template #readiness><DataReadinessSummary :title="readinessTitle" :description="readinessDescription" :tone="readinessTone" :items="readinessItems" /><EligibilitySummary v-bind="eligibilityProps" /></template>
        <template #settings><StandardParameters :supports-dose-control="state.config.value.supportsDoseControl" :mode="state.doseMode.value" :minimum="state.minimumRate.value" :maximum="state.maximumRate.value" :error="state.doseError.value" @mode="state.setDoseMode" @minimum="state.setMinimum" @maximum="state.setMaximum" /></template>
        <template #action><SubmitArea v-bind="submitProps" @check="state.checkEligibility" @submit="state.submit" @task="state.openExistingTask" @result="state.openExistingResult" /></template>
      </SpatialPrescriptionWorkflow>
    </form>
  </div>
</template>

<script setup lang="ts">
import { computed, toRef } from 'vue'
import { RouterLink, useRoute } from 'vue-router'
import { ArrowLeft, CalendarRange, ChevronRight, Layers3, Satellite as SatelliteIcon, ScanLine, ShieldAlert, ShieldCheck, Sprout } from '@lucide/vue'
import { AppAlert } from '@/design'
import type { ExpertToolKey } from '@/domain/expert'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useExpertTool } from '@/presentation/composables/useExpertTool'
import { handoffReturnLabel, handoffReturnTarget } from '@/presentation/composables/useCrossModuleHandoff'
import ToolHeader from '@/presentation/components/expert/ToolHeader.vue'
import ContextSelector from '@/presentation/components/expert/ContextSelector.vue'
import InputAssetSelector from '@/presentation/components/expert/InputAssetSelector.vue'
import StandardParameters from '@/presentation/components/expert/StandardParameters.vue'
import EligibilitySummary from '@/presentation/components/expert/EligibilitySummary.vue'
import SubmitArea from '@/presentation/components/expert/SubmitArea.vue'
import PlanningToolWorkflow from '@/presentation/components/expert/PlanningToolWorkflow.vue'
import SpatialPrescriptionWorkflow from '@/presentation/components/expert/SpatialPrescriptionWorkflow.vue'
import SpatialAoiInput from '@/presentation/components/expert/SpatialAoiInput.vue'
import DataReadinessSummary from '@/presentation/components/shared/DataReadinessSummary.vue'
import ToolHealthIndicator from '@/presentation/components/expert/ToolHealthIndicator.vue'
import ProfessionalApplicationHeader from '@/presentation/components/expert/ProfessionalApplicationHeader.vue'
import ProfessionalStageAwareness from '@/presentation/components/expert/ProfessionalStageAwareness.vue'
import ProfessionalWorkbench from '@/presentation/components/expert/ProfessionalWorkbench.vue'
import ProfessionalWorkbenchSection from '@/presentation/components/expert/ProfessionalWorkbenchSection.vue'
import CultivationProfessionalWorkbench from '@/presentation/components/expert/CultivationProfessionalWorkbench.vue'
import SpatialSafeWorkspace from '@/presentation/components/expert/SpatialSafeWorkspace.vue'
import SatelliteWorkspace from '@/presentation/components/expert/SatelliteWorkspace.vue'
import PhenologyProfessionalWorkbench from '@/presentation/components/expert/PhenologyProfessionalWorkbench.vue'
import SatelliteProfessionalWorkbench from '@/presentation/components/expert/SatelliteProfessionalWorkbench.vue'

const props = defineProps<{ toolKey: ExpertToolKey }>()
const route = useRoute()
const state = useExpertTool(toRef(props, 'toolKey'))
const isMultispectral = computed(() => state.config.value.key === 'multispectral')
const isCultivation = computed(() => state.config.value.key === 'cultivation')
const isPhenology = computed(() => state.config.value.key === 'phenology')
const isSatellite = computed(() => state.config.value.key === 'satellite')
const usesProfessionalWorkbench = computed(() => state.config.value.key === 'rgb' || isMultispectral.value || isCultivation.value || isPhenology.value || isSatellite.value)
const applicationIdentity = computed(() => isCultivation.value
  ? { category: '栽培规划', shortTitle: '栽培方案', eyebrow: '田间规划 · 栽培方案' }
  : isPhenology.value
    ? { category: '生育预测', shortTitle: '生育期', eyebrow: '时序预测 · 生育期' }
  : isSatellite.value
    ? { category: '空间追肥', shortTitle: '卫星工程', eyebrow: '卫星工程 · 空间处方' }
  : isMultispectral.value
    ? { category: '空间追肥', shortTitle: 'UAV M3M', eyebrow: '空间追肥 · UAV M3M' }
    : { category: '空间追肥', shortTitle: 'UAV RGB', eyebrow: '空间追肥 · UAV RGB' })
const returnTarget = computed(() => handoffReturnTarget(route) ?? { name: ROUTE_NAMES.expert })
const returnLabel = computed(() => handoffReturnTarget(route) ? handoffReturnLabel(route.query) : '返回专业工具')
const m3mBlocked = computed(() => state.config.value.key === 'multispectral' && state.selectedAsset.value?.message === '需要确认波段信息')
const headerReadiness = computed(() => m3mBlocked.value ? { blocked: true, message: '需要确认波段信息', description: '波段映射尚未确认，因此当前不能执行分析。' } : { blocked: false, message: '', description: '' })
const workspaceErrorTitle = computed(() => state.workspace.error.startsWith('当前账号没有查看') ? '当前生产范围不可访问' : '生产范围暂时无法加载')
const disabledReason = computed(() => state.preflightMessage.value || (!state.eligibility.value ? '请先完成分析条件检查。' : state.eligibility.value.canSubmit ? '' : state.eligibility.value.message))
const contextProps = computed(() => ({ farms: state.context.authorizedFarms, fields: state.context.authorizedFields, seasons: state.context.authorizedSeasons, farmId: state.context.selection.farmId, fieldId: state.context.selection.fieldId, seasonId: state.context.selection.seasonId, requiresField: state.config.value.requiresField }))
const eligibilityProps = computed(() => ({ eligibility: state.eligibility.value, checking: state.checking.value, preflight: state.preflightMessage.value, error: state.actionError.value }))
const submitProps = computed(() => ({ actionLabel: state.config.value.primaryActionLabel, canCheck: state.canCheck.value, canSubmit: state.canSubmit.value, checking: state.checking.value, submitting: state.submitting.value, disabledReason: disabledReason.value, hasExistingTask: Boolean(state.createdTaskId.value || state.eligibility.value?.hasExistingTask), hasExistingResult: Boolean(state.createdResultId.value || state.eligibility.value?.hasExistingResult), createdTask: Boolean(state.createdTaskId.value), createdResult: Boolean(state.createdResultId.value) }))
const cultivationProps = computed(() => ({
  ...contextProps.value,
  mode: state.cultivationMode.value,
  selectedFieldIds: state.selectedCultivationFieldIds.value,
  samplingOptions: state.cultivationSamplingOptions.value,
  samplingLoading: state.cultivationSamplingLoading.value,
  bindingSaving: state.cultivationBindingSaving.value,
  inputs: state.cultivationInputs,
  inputsComplete: state.cultivationInputsComplete.value,
  preflight: state.cultivationPreflight.value,
  childTasks: state.cultivationChildTasks.value,
  batchId: state.cultivationBatchId.value,
  eligibility: state.eligibility.value,
  preflightMessage: state.preflightMessage.value,
  actionError: state.actionError.value,
  actionLabel: state.config.value.primaryActionLabel,
  canCheck: state.canCheck.value,
  canSubmit: state.canSubmit.value,
  checking: state.checking.value,
  submitting: state.submitting.value,
  hasExistingTask: Boolean(state.createdTaskId.value || state.eligibility.value?.hasExistingTask),
  hasExistingResult: Boolean(state.createdResultId.value || state.eligibility.value?.hasExistingResult),
  createdTask: Boolean(state.createdTaskId.value),
  createdResult: Boolean(state.createdResultId.value),
}))
const phenologyProps = computed(() => ({ ...contextProps.value, eligibility: state.eligibility.value, preflight: state.preflightMessage.value, actionError: state.actionError.value, actionLabel: state.config.value.primaryActionLabel, canCheck: state.canCheck.value, canSubmit: state.canSubmit.value, checking: state.checking.value, submitting: state.submitting.value, hasExistingTask: Boolean(state.createdTaskId.value || state.eligibility.value?.hasExistingTask), hasExistingResult: Boolean(state.createdResultId.value || state.eligibility.value?.hasExistingResult), createdTask: Boolean(state.createdTaskId.value), createdResult: Boolean(state.createdResultId.value) }))
const satelliteProps = computed(() => ({ ...contextProps.value, hasAoi: state.hasAoi.value, doseMode: state.doseMode.value, minimum: state.minimumRate.value, maximum: state.maximumRate.value, doseError: state.doseError.value, eligibility: state.eligibility.value, preflight: state.preflightMessage.value, actionError: state.actionError.value, actionLabel: state.config.value.primaryActionLabel, canCheck: state.canCheck.value, canSubmit: state.canSubmit.value, checking: state.checking.value, submitting: state.submitting.value, hasExistingTask: Boolean(state.createdTaskId.value || state.eligibility.value?.hasExistingTask), hasExistingResult: Boolean(state.createdResultId.value || state.eligibility.value?.hasExistingResult), createdTask: Boolean(state.createdTaskId.value), createdResult: Boolean(state.createdResultId.value) }))
const readinessTone = computed(() => state.eligibility.value?.canSubmit ? 'ready' : state.preflightMessage.value || (state.eligibility.value && !state.eligibility.value.canSubmit) ? 'attention' : 'neutral')
const readinessTitle = computed(() => state.eligibility.value?.canSubmit ? '分析条件已准备完成' : state.eligibility.value?.message || state.preflightMessage.value || '基础输入已齐，等待受控检查')
const readinessDescription = computed(() => state.config.value.key === 'multispectral' && state.selectedAsset.value?.message === '需要确认波段信息' ? '多光谱数据资格更严格：影像已选择，但波段信息尚未得到可信确认，因此当前不能执行。' : '这里汇总真实上下文、输入数据和资格状态，不表示模型置信度。')
const contextReady = computed(() => Boolean(state.context.selection.farmId && state.context.selection.seasonId && (!state.config.value.requiresField || state.context.selection.fieldId)))
const assetReady = computed(() => Boolean(state.selectedAsset.value?.eligible))
const parameterReady = computed(() => !state.doseError.value && (state.doseMode.value === 'AUTO' || (state.minimumRate.value !== null && state.maximumRate.value !== null)))
const m3mBandConfirmed = computed(() => isMultispectral.value && Boolean(state.selectedAsset.value?.eligible))
const activeStage = computed(() => !contextReady.value ? 1 : !assetReady.value ? 2 : 3)
const professionalStages = computed(() => isMultispectral.value ? [
  { id: 'scope', index: '01', label: '生产范围', target: 'professional-stage-scope', complete: activeStage.value > 1, current: activeStage.value === 1 },
  { id: 'asset', index: '02', label: '多光谱与资格', target: 'professional-stage-asset', complete: activeStage.value > 2, current: activeStage.value === 2 },
  { id: 'parameters', index: '03', label: '处方控制', target: 'professional-stage-parameters', complete: false, current: activeStage.value === 3 },
] : [
  { id: 'scope', index: '01', label: '生产范围', target: 'professional-stage-scope', complete: activeStage.value > 1, current: activeStage.value === 1 },
  { id: 'asset', index: '02', label: '分析影像', target: 'professional-stage-asset', complete: activeStage.value > 2, current: activeStage.value === 2 },
  { id: 'parameters', index: '03', label: '处方控制', target: 'professional-stage-parameters', complete: false, current: activeStage.value === 3 },
])
const readinessItems = computed(() => {
  const inputValue = state.config.value.assetModality ? state.selectedAsset.value?.message || '尚未选择' : state.config.value.requiresAoi ? state.hasAoi.value ? 'AOI 已确认' : 'AOI 待确认' : '无需影像'
  return [{ label: '生产范围', value: contextReady.value ? '已确认' : '尚未完成' }, { label: '输入数据', value: inputValue }, { label: '参数', value: state.doseError.value || '符合当前设置' }, { label: '资格', value: state.eligibility.value?.message || '等待检查' }]
})
const currentField = computed(() => state.context.authorizedFields.find(item => item.field_id === state.context.selection.fieldId)?.field_name || '生产范围')
const doseModeLabel = computed(() => state.doseMode.value === 'AUTO' ? '自动计算' : '自定义范围')
const executionSummary = computed(() => `${currentField.value} · ${state.selectedAsset.value ? isMultispectral.value ? 'M3M 多光谱影像' : 'RGB 影像' : isMultispectral.value ? '待选多光谱影像' : '待选 RGB 影像'} · ${doseModeLabel.value}`)
const executionStatusTitle = computed(() => state.checking.value ? '正在检查分析条件' : state.eligibility.value?.canSubmit ? '已满足执行条件' : m3mBlocked.value ? '波段信息未确认，当前不能执行' : state.doseError.value ? '处方范围需要调整' : state.actionError.value || state.preflightMessage.value || '配置完成后检查分析条件')
const compactReadinessTitle = computed(() => isCultivation.value && state.cultivationPreflight.value
  ? state.cultivationPreflight.value.can_submit
    ? `全部就绪 · ${state.cultivationPreflight.value.ready_count}/${state.cultivationPreflight.value.selected_count}`
    : `整批阻断 · ${state.cultivationPreflight.value.blocked_count} 个田块`
  : state.eligibility.value?.canSubmit
  ? '已就绪，可执行'
  : isCultivation.value && state.eligibility.value?.status === 'working'
    ? '已有栽培方案任务'
    : isCultivation.value && state.eligibility.value?.status === 'complete'
      ? '已有栽培方案成果'
      : isPhenology.value && state.eligibility.value?.status === 'working'
        ? '已有生育期预测任务'
        : isPhenology.value && state.eligibility.value?.status === 'complete'
          ? '已有生育期预测成果'
          : m3mBlocked.value
            ? '波段信息未确认'
            : state.doseError.value
              ? '范围需调整'
              : state.eligibility.value?.message || state.preflightMessage.value || '等待资格检查')
const m3mQualificationTitle = computed(() => m3mBandConfirmed.value ? '波段来源已满足当前工具要求' : m3mBlocked.value ? '影像已选择，但波段信息未可信确认' : '等待多光谱资产进入资格核对')
const m3mQualificationDescription = computed(() => m3mBlocked.value ? '当前页面没有波段确认操作，系统不会根据文件名或影像内容猜测波段；执行保持阻断。' : m3mBandConfirmed.value ? '当前资产资格来自受控状态，仍需完成分析条件检查。' : '页面将分别呈现资产、波段真值、服务和执行准备。')
function focusStage(target: string) {
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  document.getElementById(target)?.scrollIntoView({ behavior: reducedMotion ? 'auto' : 'smooth', block: 'start' })
}
</script>

<style scoped>
.professional-tool { box-sizing: border-box; display: grid; gap: var(--v2-space-6); margin: 0 auto; max-width: var(--v2-content-standard); min-height: 100%; padding: var(--v2-space-7); }
.professional-tool > nav { align-items: center; background: var(--v2-color-navigation-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); box-shadow: inset 4px 0 0 var(--v2-color-data-strong); color: var(--app-color-text-muted); display: flex; font: var(--v2-type-caption); gap: var(--app-space-3); justify-content: space-between; padding: var(--v2-space-3) var(--v2-space-4); }
.professional-tool > nav a { align-items: center; color: var(--v2-color-brand-active); display: inline-flex; font: var(--v2-type-label); gap: var(--v2-space-2); text-decoration: none; }
.professional-tool > nav a:focus-visible { outline: 3px solid var(--app-color-focus-ring); }
.professional-tool__workflow { min-width: 0; }
.professional-tool--workbench { gap: 10px; max-width: 1180px; padding: 18px 24px 32px; }
.professional-tool--workbench > .professional-breadcrumb { background: transparent; border: 0; border-radius: 0; box-shadow: none; color: var(--v2-professional-hierarchy-muted); gap: 6px; justify-content: flex-start; min-height: 24px; padding: 0; }
.professional-breadcrumb a { color: var(--v2-professional-identity) !important; font-size: 12px !important; font-weight: 650 !important; }
.professional-breadcrumb span, .professional-breadcrumb strong { font-size: 12px; }
.professional-breadcrumb strong { color: var(--v2-professional-hierarchy-strong); font-weight: 650; }
.professional-tool--workbench .professional-tool__workflow { background: transparent; border: 0; padding: 0; }
.professional-tool-workspace { display: grid; gap: 9px; }
.professional-workbench-section :deep(.context-selector legend), .professional-workbench-section :deep(.asset-selector legend), .professional-workbench-section :deep(.standard-parameters legend) { clip: rect(0 0 0 0); clip-path: inset(50%); height: 1px; overflow: hidden; position: absolute; white-space: nowrap; width: 1px; }
.professional-workbench-section :deep(.context-selector fieldset > p), .professional-workbench-section :deep(.asset-selector fieldset > p) { display: none; }
.professional-workbench-section :deep(.context-selector__grid) { background: transparent; border: 0; border-radius: 0; gap: 12px; padding: 0; }
.professional-workbench :deep(.app-field) { gap: 6px; }
.professional-workbench :deep(.app-field__label) { color: var(--v2-professional-field-label); font-size: 12px; font-weight: 650; line-height: 18px; }
.professional-workbench :deep(.app-select-wrap), .professional-workbench :deep(.app-input-wrap) { background: var(--v2-professional-surface); border-color: var(--v2-professional-control-border); border-radius: var(--v2-radius-control); box-shadow: var(--v2-professional-control-inset); min-height: 40px; }
.professional-workbench :deep(.app-select-wrap:hover), .professional-workbench :deep(.app-input-wrap:hover) { border-color: var(--v2-professional-control-border-hover); }
.professional-workbench :deep(.app-select-wrap:focus-within), .professional-workbench :deep(.app-input-wrap:focus-within) { border-color: var(--v2-professional-accent); box-shadow: var(--v2-professional-control-focus); outline: 0; }
.professional-workbench :deep(.app-select), .professional-workbench :deep(.app-input) { font-size: 14px; height: 38px; padding-left: 12px; }
.m3m-qualification { align-items: center; background: var(--v2-professional-surface); border: 1px solid var(--v2-professional-divider); border-radius: var(--v2-radius-control); display: grid; gap: 12px; grid-template-columns: minmax(0, 1fr) minmax(0, .95fr); margin-top: 9px; padding: 9px 11px; }
.m3m-qualification--blocked { background: var(--v2-professional-attention-soft); border-color: var(--v2-color-border-strong); box-shadow: inset 2px 0 0 var(--v2-professional-attention); }
.m3m-qualification__summary { align-items: center; display: grid; gap: 10px; grid-template-columns: auto minmax(0, 1fr); }
.m3m-qualification__icon { align-items: center; background: var(--v2-professional-identity-soft); border: 1px solid var(--v2-professional-identity-border); border-radius: 8px; color: var(--v2-professional-identity); display: inline-flex; height: 38px; justify-content: center; width: 38px; }
.m3m-qualification--blocked .m3m-qualification__icon { background: var(--v2-professional-attention-soft); border-color: var(--v2-color-border-strong); color: var(--v2-professional-attention-strong); }
.m3m-qualification--ready .m3m-qualification__icon { background: var(--v2-professional-ready-soft); color: var(--v2-professional-ready-strong); }
.m3m-qualification__asset { color: var(--v2-professional-text-muted); display: block; font-size: 10px; line-height: 14px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.m3m-qualification h3 { color: var(--v2-professional-heading); font-size: 14px; line-height: 19px; margin: 0; }
.m3m-qualification__summary p { color: var(--v2-professional-text-secondary); font-size: 12px; line-height: 17px; margin: 1px 0 0; }
.m3m-qualification__facts { display: grid; gap: 8px; grid-template-columns: repeat(4, minmax(0, 1fr)); margin: 0; }
.m3m-qualification__facts div { background: var(--v2-professional-surface); border: 1px solid var(--v2-professional-divider); border-radius: 6px; display: grid; gap: 1px; min-height: 40px; padding: 5px 7px; }
.m3m-qualification__facts dt { color: var(--v2-professional-text-muted); font-size: 10px; font-weight: 650; line-height: 14px; }
.m3m-qualification__facts dd { color: var(--v2-professional-readiness-neutral); font-size: 12px; font-weight: 700; line-height: 17px; margin: 0; }
.m3m-qualification__facts div.is-ready dd { color: var(--v2-professional-ready-strong); }
.m3m-qualification__facts div.is-blocked { background: var(--v2-professional-attention-soft); border-color: var(--v2-color-border-strong); }
.m3m-qualification__facts div.is-blocked dd { color: var(--v2-professional-attention-strong); }
@media (min-width: 1600px) { .professional-tool--workbench { max-width: 1280px; } }
@media (max-width: 1199px) {
  .professional-tool--workbench { max-width: 100%; padding-inline: 20px; }
  .m3m-qualification { grid-template-columns: minmax(0, 1fr); }
}
@media (max-width: 768px) {
  .professional-tool { gap: var(--v2-space-4); padding: var(--v2-space-4) var(--v2-space-3) calc(var(--v2-content-safe-bottom) + var(--v2-space-6)); }
  .professional-tool > nav a { min-height: var(--v2-touch-target-min); }
  .professional-tool__workflow { padding-top: var(--v2-space-4); }
  .professional-tool--workbench { gap: 8px; padding-left: 16px; padding-right: 16px; padding-top: 14px; }
  .professional-tool--workbench .professional-tool__workflow { padding-top: 0; }
  .m3m-qualification__facts { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}
@media (max-width: 520px) {
  .professional-tool--workbench { padding-left: 12px; padding-right: 12px; }
  .professional-tool--workbench > .professional-breadcrumb { flex-wrap: wrap; row-gap: 2px; }
}
</style>
