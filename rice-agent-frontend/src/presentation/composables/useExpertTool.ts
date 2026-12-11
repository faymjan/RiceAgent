import {
  computed,
  onBeforeUnmount,
  onMounted,
  reactive,
  ref,
  toValue,
  watch,
  type MaybeRef,
} from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  assetMatchesExpertModality,
  buildExpertCreatePayload,
  buildExpertDataAvailability,
  buildExpertRecommendPayload,
  mapExpertAsset,
  mapExpertAvailability,
  mapExpertRecommendation,
  validateDoseRange,
} from '@/adapters/expert'
import type { ExpertCreateTaskPayload } from '@/adapters/expert'
import type { DoseControlMode, ExpertEligibilityPresentation, ExpertToolKey } from '@/domain/expert'
import { getExpertToolConfig } from '@/presentation/config/expertToolConfigs'
import { expertToolServices, type ExpertToolServices } from '@/presentation/services/expertTools'
import { ROUTE_NAMES } from '@/router/routeNames'
import { useAuthStore } from '@/stores/auth'
import { useContextStore } from '@/stores/context'
import { useWorkspaceStore } from '@/stores/workspace'
import type {
  AgentAlgorithmRecommendRequest,
  AgentAlgorithmToolRecommendation,
  CultivationChildTaskState,
  CultivationExecutionInputs,
  CultivationSamplingOptionsResponse,
} from '@/types/agentAlgorithmTools'
import { handoffId, toolHandoffQuery } from './useCrossModuleHandoff'
import type { SubmissionEnvelope } from '@/api/agentRouting'
import { submissionReason } from '@/api/submissions'

export type CultivationSelectionMode = 'SINGLE_FIELD' | 'MULTI_FIELD'
export type CultivationInputKey = keyof CultivationExecutionInputs
export const CULTIVATION_FIELD_SELECTION_MAX = 100

const emptyCultivationInputs = (): CultivationExecutionInputs => ({
  target_yield_kg_per_mu: null,
  seed_purity_percent: null,
  germination_rate_percent: null,
  emergence_rate_percent: null,
  thousand_grain_weight_g: null,
  optimal_density_plants_m2: null,
})

function newIdempotencyKey() {
  const random = typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `${Date.now()}-${Math.random().toString(16).slice(2)}`
  return `cultivation-${random}`
}

export function useExpertTool(toolKey: MaybeRef<ExpertToolKey>, services: ExpertToolServices = expertToolServices) {
  const auth = useAuthStore()
  const context = useContextStore()
  const workspace = useWorkspaceStore()
  const router = useRouter()
  const route = useRoute()
  const config = computed(() => getExpertToolConfig(toValue(toolKey)))
  const healthLoading = ref(true)
  const availability = ref<ReturnType<typeof mapExpertAvailability> | null>(null)
  const selectedAssetId = ref('')
  const hasAoi = ref(false)
  const doseMode = ref<DoseControlMode>('AUTO')
  const minimumRate = ref<number | null>(null)
  const maximumRate = ref<number | null>(null)
  const checking = ref(false)
  const submitting = ref(false)
  const actionError = ref('')
  const recommendation = ref<AgentAlgorithmToolRecommendation | null>(null)
  const eligibility = ref<ExpertEligibilityPresentation | null>(null)
  const createdTaskId = ref('')
  const createdResultId = ref('')

  const cultivationMode = ref<CultivationSelectionMode>('SINGLE_FIELD')
  const selectedCultivationFieldIds = ref<string[]>([])
  const cultivationSamplingOptions = ref<Record<string, CultivationSamplingOptionsResponse>>({})
  const cultivationSamplingLoading = ref<Record<string, boolean>>({})
  const cultivationBindingSaving = ref<Record<string, boolean>>({})
  const cultivationInputs = reactive<CultivationExecutionInputs>(emptyCultivationInputs())
  const cultivationBatchId = ref('')
  const cultivationChildTasks = ref<CultivationChildTaskState[]>([])
  let cultivationIdempotencyKey = ''
  let qualificationFingerprint = ''
  let restoringDraft = true
  let draftOwner = ''
  function draftKey() { return `rice-cultivation-draft-v1:${auth.currentUser?.id}:${auth.currentOrg?.id}` }
  function persistDraft() {
    if (restoringDraft || !isCultivation.value || typeof localStorage === 'undefined') return
    try { localStorage.setItem(draftKey(), JSON.stringify({farm:context.selection.farmId,season:context.selection.seasonId,fields:selectedCultivationFieldIds.value,mode:cultivationMode.value,inputs:{...cultivationInputs}})) } catch {}
  }
  let epoch = 0
  let controller: AbortController | null = null

  const isCultivation = computed(() => config.value.key === 'cultivation')

  function currentCultivationSelections() {
    return selectedCultivationFieldIds.value.map(fieldId => ({
      field_id: fieldId,
      effective_sampling_point_id:
        cultivationSamplingOptions.value[fieldId]?.current_sampling_point_id ?? null,
    }))
  }

  function scopeKey() {
    const cultivation = isCultivation.value
      ? JSON.stringify({
          fields: currentCultivationSelections(),
          inputs: cultivationInputs,
          mode: cultivationMode.value,
        })
      : ''
    return `${auth.currentUser?.id || ''}:${auth.currentOrg?.id || ''}:${context.selection.farmId}:${context.selection.fieldId}:${context.selection.seasonId}:${config.value.key}:${cultivation}`
  }

  function resetDecision() {
    recommendation.value = null
    eligibility.value = null
    actionError.value = ''
    createdTaskId.value = ''
    createdResultId.value = ''
    cultivationBatchId.value = ''
    cultivationChildTasks.value = []
  }

  function resetCultivationRequestIdentity() {
    cultivationIdempotencyKey = ''
    qualificationFingerprint = ''
  }

  function resetCultivationState() {
    cultivationMode.value = 'SINGLE_FIELD'
    selectedCultivationFieldIds.value = []
    cultivationSamplingOptions.value = {}
    cultivationSamplingLoading.value = {}
    cultivationBindingSaving.value = {}
    Object.assign(cultivationInputs, emptyCultivationInputs())
    resetCultivationRequestIdentity()
  }

  function invalidate() {
    epoch += 1
    controller?.abort()
    controller = null
  }

  const assetOptions = computed(() => config.value.assetModality
    ? workspace.assets
        .filter(asset => assetMatchesExpertModality(asset, config.value.assetModality!))
        .map(asset => mapExpertAsset(asset, config.value.assetModality!))
    : [])
  const selectedAsset = computed(() => assetOptions.value.find(asset => asset.id === selectedAssetId.value) ?? null)
  const doseError = computed(() => validateDoseRange(doseMode.value, minimumRate.value, maximumRate.value))
  const scope = computed(() => ({
    farm_id: context.selection.farmId || null,
    field_id: isCultivation.value ? null : context.selection.fieldId || null,
    season_id: context.selection.seasonId || null,
    aoi_scope: hasAoi.value ? { confirmed: true } : null,
  }))
  const cultivationInputsComplete = computed(() => [
    cultivationInputs.target_yield_kg_per_mu,
    cultivationInputs.seed_purity_percent,
    cultivationInputs.germination_rate_percent,
    cultivationInputs.emergence_rate_percent,
    cultivationInputs.thousand_grain_weight_g,
  ].every(value => typeof value === 'number' && Number.isFinite(value) && value > 0))
  const cultivationPreflight = computed(() => recommendation.value?.cultivation_preflight ?? null)

  const preflightMessage = computed(() => {
    if (healthLoading.value) return '正在检查服务状态。'
    // Cultivation source preflight is local and safe even while native is down.
    // canSubmit still independently requires native availability.
    if (!isCultivation.value && !availability.value?.available) return '专业模型服务暂不可用。'
    if (!context.selection.farmId) return '还需要选择农场。'
    if (isCultivation.value) {
      if (!selectedCultivationFieldIds.value.length) return '至少选择一个田块。'
      if (!context.selection.seasonId) return '还需要选择同一农场内的生产季。'
      if (selectedCultivationFieldIds.value.some(id => cultivationSamplingLoading.value[id])) {
        return '正在读取逐田块采样绑定。'
      }
      if (selectedCultivationFieldIds.value.some(id => !cultivationSamplingOptions.value[id])) {
        return '逐田块采样状态尚未完成核验。'
      }
      if (!cultivationInputsComplete.value) return '还需要填写完整的目标产量与种子质量输入。'
      return ''
    }
    if (config.value.requiresField && !context.selection.fieldId) return '还需要选择田块。'
    if (!context.selection.seasonId) return '还需要选择生产季。'
    if (config.value.assetModality && !selectedAsset.value) return '缺少可用于分析的数据。'
    if (selectedAsset.value && !selectedAsset.value.eligible) return selectedAsset.value.message
    if (config.value.requiresAoi && !hasAoi.value) return '还需要确认真实 AOI 或卫星覆盖条件。'
    return doseError.value
  })
  const canCheck = computed(() => !preflightMessage.value && !checking.value && !submitting.value)
  const canSubmit = computed(() => Boolean(
    eligibility.value?.canSubmit
      && availability.value?.available
      && !preflightMessage.value
      && (!isCultivation.value || cultivationPreflight.value?.can_submit),
  ))

  async function restoreRouteContext() {
    const farmId = handoffId(route.query, 'farm')
    const fieldId = handoffId(route.query, 'field')
    const seasonId = handoffId(route.query, 'season')
    const assetId = handoffId(route.query, 'asset')
    if (isCultivation.value) {
      // Season choices are authorized only after the selected field loads.
      if (farmId && !await workspace.changeFarm(farmId)) return false
      if (fieldId && !await workspace.changeField(fieldId)) return false
      if (seasonId && !await workspace.changeSeason(seasonId)) return false
    } else {
      if (farmId && !context.selectFarm(farmId)) return false
      if (fieldId && !context.selectField(fieldId)) return false
      if (seasonId && !context.selectSeason(seasonId)) return false
      if (farmId || fieldId || seasonId) await workspace.refreshCatalog()
    }
    if (assetId && assetOptions.value.some(asset => asset.id === assetId)) selectedAssetId.value = assetId
    const dose = typeof route.query.dose === 'string' && ['AUTO', 'USER_RANGE'].includes(route.query.dose)
      ? route.query.dose as DoseControlMode
      : null
    const min = typeof route.query.min === 'string' ? Number(route.query.min) : null
    const max = typeof route.query.max === 'string' ? Number(route.query.max) : null
    if (dose) doseMode.value = dose
    if (dose === 'USER_RANGE') {
      minimumRate.value = Number.isFinite(min) ? min : null
      maximumRate.value = Number.isFinite(max) ? max : null
    }
    return true
  }

  async function loadCultivationSamplingOptions(fieldIds = selectedCultivationFieldIds.value) {
    const farmId = context.selection.farmId
    const seasonId = context.selection.seasonId
    if (!isCultivation.value || !farmId || !seasonId || !fieldIds.length) return false
    const requestScope = `${farmId}:${seasonId}`
    cultivationSamplingLoading.value = {
      ...cultivationSamplingLoading.value,
      ...Object.fromEntries(fieldIds.map(id => [id, true])),
    }
    const outcomes = await Promise.allSettled(fieldIds.map(fieldId =>
      services.getCultivationSamplingOptions(
        { farm_id: farmId, field_id: fieldId, season_id: seasonId },
      ),
    ))
    if (requestScope !== `${context.selection.farmId}:${context.selection.seasonId}`) return false
    const next = { ...cultivationSamplingOptions.value }
    let failed = false
    outcomes.forEach((outcome, index) => {
      const fieldId = fieldIds[index]
      if (outcome.status === 'fulfilled') next[fieldId] = outcome.value
      else {
        delete next[fieldId]
        failed = true
      }
    })
    cultivationSamplingOptions.value = next
    cultivationSamplingLoading.value = {
      ...cultivationSamplingLoading.value,
      ...Object.fromEntries(fieldIds.map(id => [id, false])),
    }
    if (failed) actionError.value = '部分田块的采样绑定暂时无法读取，当前批次保持阻断。'
    return !failed
  }

  async function load() {
    restoringDraft = true
    if (draftOwner !== draftKey()) { resetCultivationState(); draftOwner = draftKey() }
    invalidate()
    const requestEpoch = ++epoch
    const authScope = `${auth.currentUser?.id || ''}:${auth.currentOrg?.id || ''}`
    const isCurrent = () => requestEpoch === epoch && authScope === `${auth.currentUser?.id || ''}:${auth.currentOrg?.id || ''}`
    controller = new AbortController()
    healthLoading.value = true
    availability.value = null
    resetDecision()
    await workspace.refreshCatalog()
    if (!isCurrent()) return false
    await restoreRouteContext()
    if (!isCurrent()) return false
    if (isCultivation.value && context.selection.fieldId) {
      selectedCultivationFieldIds.value = [context.selection.fieldId]
    }
    if (isCultivation.value && typeof localStorage !== 'undefined') {
      try {
        const draft = JSON.parse(localStorage.getItem(draftKey()) || 'null')
        if (draft && (!route.query.farm || route.query.farm === draft.farm)) {
          if (draft.farm) await workspace.changeFarm(draft.farm)
          if (!isCurrent()) return false
          const valid = Array.isArray(draft.fields) ? draft.fields.filter((id: string) => workspace.catalog.fields.some(f => f.field_id === id && f.farm_id === draft.farm)) : []
          if (valid[0]) await workspace.changeField(valid[0])
          if (!isCurrent()) return false
          if (draft.season) await workspace.changeSeason(draft.season)
          if (!isCurrent()) return false
          selectedCultivationFieldIds.value = valid
          cultivationMode.value = draft.mode === 'MULTI_FIELD' ? 'MULTI_FIELD' : 'SINGLE_FIELD'
          for (const key of Object.keys(cultivationInputs) as CultivationInputKey[]) {
            const value = draft.inputs?.[key]
            cultivationInputs[key] = typeof value === 'number' && Number.isFinite(value) ? value : null
          }
        }
      } catch {}
    }
    const [metadataOutcome, healthOutcome] = await Promise.allSettled([
      services.getMetadata(config.value.algorithmKey, controller.signal),
      services.getHealth(controller.signal),
    ])
    if (
      requestEpoch !== epoch
      || authScope !== `${auth.currentUser?.id || ''}:${auth.currentOrg?.id || ''}`
      || auth.authStatus !== 'authenticated'
    ) return false
    const metadata = metadataOutcome.status === 'fulfilled' ? metadataOutcome.value : null
    const service = healthOutcome.status === 'fulfilled'
      ? healthOutcome.value.services.find(item => item.key === config.value.serviceKey)
      : null
    availability.value = mapExpertAvailability(config.value, metadata, service)
    healthLoading.value = false
    if (isCultivation.value) await loadCultivationSamplingOptions()
    const batchId = handoffId(route.query, 'batch')
    if (isCultivation.value && batchId) {
      const batch = await services.getCultivationBatch(batchId, controller.signal)
      if (requestEpoch !== epoch || authScope !== `${auth.currentUser?.id || ''}:${auth.currentOrg?.id || ''}`) return false
      cultivationBatchId.value = batch.batch_id
      cultivationChildTasks.value = batch.child_tasks
    }
    restoringDraft = false
    return availability.value.available
  }

  async function selectFarm(farmId: string) {
    resetDecision()
    selectedAssetId.value = ''
    hasAoi.value = false
    if (isCultivation.value) {
      selectedCultivationFieldIds.value = []
      cultivationSamplingOptions.value = {}
      resetCultivationRequestIdentity()
    }
    await workspace.changeFarm(farmId)
  }

  async function selectField(fieldId: string) {
    resetDecision()
    selectedAssetId.value = ''
    await workspace.changeField(fieldId)
    if (isCultivation.value) {
      selectedCultivationFieldIds.value = fieldId ? [fieldId] : []
      cultivationSamplingOptions.value = {}
      resetCultivationRequestIdentity()
    }
  }

  async function selectSeason(seasonId: string) {
    resetDecision()
    selectedAssetId.value = ''
    await workspace.changeSeason(seasonId)
    if (isCultivation.value) {
      cultivationSamplingOptions.value = {}
      resetCultivationRequestIdentity()
      await loadCultivationSamplingOptions()
    }
  }

  async function setCultivationMode(mode: CultivationSelectionMode) {
    if (cultivationMode.value === mode) return
    const hadPreflight = Boolean(cultivationPreflight.value)
    cultivationMode.value = mode
    if (mode === 'SINGLE_FIELD' && selectedCultivationFieldIds.value.length > 1) {
      selectedCultivationFieldIds.value = selectedCultivationFieldIds.value.slice(0, 1)
    }
    resetDecision()
    resetCultivationRequestIdentity()
    await loadCultivationSamplingOptions()
    if (hadPreflight && canCheck.value) await checkEligibility()
  }

  async function toggleCultivationField(fieldId: string) {
    const hadPreflight = Boolean(cultivationPreflight.value)
    const selected = selectedCultivationFieldIds.value.includes(fieldId)
    if (cultivationMode.value === 'SINGLE_FIELD') {
      if (selected && selectedCultivationFieldIds.value.length === 1) {
        selectedCultivationFieldIds.value = []
        cultivationSamplingOptions.value = {}
        resetDecision()
        resetCultivationRequestIdentity()
        return
      }
      selectedCultivationFieldIds.value = [fieldId]
      cultivationSamplingOptions.value = {}
      resetDecision()
      resetCultivationRequestIdentity()
      await workspace.changeField(fieldId)
      await loadCultivationSamplingOptions()
      return
    }
    if (!selected && selectedCultivationFieldIds.value.length >= CULTIVATION_FIELD_SELECTION_MAX) {
      actionError.value = `每次最多选择 ${CULTIVATION_FIELD_SELECTION_MAX} 个田块。`
      return
    }
    selectedCultivationFieldIds.value = selected
      ? selectedCultivationFieldIds.value.filter(id => id !== fieldId)
      : [...selectedCultivationFieldIds.value, fieldId]
    resetDecision()
    resetCultivationRequestIdentity()
    if (!selected && !context.selection.fieldId) await workspace.changeField(fieldId)
    await loadCultivationSamplingOptions(selected ? selectedCultivationFieldIds.value : [fieldId])
    if (hadPreflight && canCheck.value) await checkEligibility()
  }

  async function bindCultivationSample(fieldId: string, samplingPointId: string) {
    const farmId = context.selection.farmId
    const seasonId = context.selection.seasonId
    if (!farmId || !seasonId || !selectedCultivationFieldIds.value.includes(fieldId)) return false
    const hadPreflight = Boolean(cultivationPreflight.value)
    cultivationBindingSaving.value = { ...cultivationBindingSaving.value, [fieldId]: true }
    actionError.value = ''
    try {
      await services.putCultivationSamplingBinding(fieldId, {
        farm_id: farmId,
        season_id: seasonId,
        effective_sampling_point_id: samplingPointId,
      })
      resetDecision()
      resetCultivationRequestIdentity()
      await loadCultivationSamplingOptions([fieldId])
      if (hadPreflight && canCheck.value) await checkEligibility()
      return true
    } catch {
      actionError.value = '采样绑定未保存；系统不会使用其他田块或默认采样数据替代。'
      return false
    } finally {
      cultivationBindingSaving.value = { ...cultivationBindingSaving.value, [fieldId]: false }
    }
  }

  function setCultivationInput(key: CultivationInputKey, rawValue: string) {
    const value = rawValue.trim() === '' ? null : Number(rawValue)
    cultivationInputs[key] = value !== null && Number.isFinite(value) ? value : null
    resetDecision()
    resetCultivationRequestIdentity()
  }

  function selectAsset(assetId: string) {
    resetDecision()
    selectedAssetId.value = assetId
  }
  function setAoi(value: boolean) {
    resetDecision()
    hasAoi.value = value
  }
  function setDoseMode(value: DoseControlMode) {
    resetDecision()
    doseMode.value = value
    if (value === 'AUTO') {
      minimumRate.value = null
      maximumRate.value = null
    }
  }
  function setMinimum(value: string) {
    resetDecision()
    minimumRate.value = value === '' ? null : Number(value)
  }
  function setMaximum(value: string) {
    resetDecision()
    maximumRate.value = value === '' ? null : Number(value)
  }

  function cultivationRecommendPayload(base: AgentAlgorithmRecommendRequest): AgentAlgorithmRecommendRequest {
    if (!isCultivation.value) return base
    return {
      ...base,
      selected_fields: currentCultivationSelections(),
      cultivation_inputs: { ...cultivationInputs },
    }
  }

  function cultivationCreatePayload(base: ExpertCreateTaskPayload): ExpertCreateTaskPayload {
    if (!isCultivation.value) return base
    cultivationIdempotencyKey ||= newIdempotencyKey()
    return {
      ...base,
      selected_fields: currentCultivationSelections(),
      cultivation_inputs: { ...cultivationInputs },
      idempotency_key: cultivationIdempotencyKey,
    }
  }

  function cultivationEnvelope(): SubmissionEnvelope {
    cultivationIdempotencyKey ||= newIdempotencyKey()
    return {tool:'cultivation',mode:'cultivation_batch',request_id:cultivationIdempotencyKey,idempotency_key:cultivationIdempotencyKey,execution_freshness:'FRESH_REQUIRED',assets:[],parameters:{},
      scope:{farm_id:context.selection.farmId || undefined,season_id:context.selection.seasonId || undefined,fields:currentCultivationSelections().map(f => ({field_id:f.field_id,effective_sampling_point_id:f.effective_sampling_point_id || undefined}))},
      cultivation_inputs:Object.fromEntries(Object.entries(cultivationInputs).filter(([,v]) => v !== null)),expected_input_fingerprint:qualificationFingerprint || undefined}
  }

  async function cultivationSourceChanged() {
    resetDecision()
    resetCultivationRequestIdentity()
    if (canCheck.value) await checkEligibility()
  }

  async function checkEligibility() {
    if (!canCheck.value) return false
    const requestEpoch = ++epoch
    controller?.abort()
    controller = new AbortController()
    const requestScope = scopeKey()
    checking.value = true
    resetDecision()
    try {
      const dataAvailability = buildExpertDataAvailability(config.value, selectedAsset.value, hasAoi.value)
      if (isCultivation.value) {
        dataAvailability.has_soil_data = currentCultivationSelections().every(
          item => Boolean(item.effective_sampling_point_id),
        )
        dataAvailability.has_cultivation_data = cultivationInputsComplete.value
      }
      const payload = cultivationRecommendPayload(
        buildExpertRecommendPayload(config.value, scope.value, dataAvailability),
      )
      const raw = await services.recommend(payload, controller.signal)
      if (requestEpoch !== epoch || requestScope !== scopeKey()) return false
      recommendation.value = raw
      eligibility.value = mapExpertRecommendation(raw, config.value.algorithmKey)
      if (isCultivation.value && services.qualifySubmission) {
        const qualification = await services.qualifySubmission(cultivationEnvelope(), controller.signal)
        if (requestEpoch !== epoch || requestScope !== scopeKey()) return false
        qualificationFingerprint = qualification.input_fingerprint || ''
        eligibility.value = {...eligibility.value, canSubmit:qualification.ready && Boolean(raw.cultivation_preflight?.can_submit), message:qualification.reason_codes.map(submissionReason).join('；') || eligibility.value.message}
      }
      return eligibility.value.canSubmit
    } catch (cause) {
      if (requestEpoch !== epoch || (cause instanceof Error && cause.name === 'AbortError')) return false
      actionError.value = '资格检查暂时无法完成，请稍后重试。'
      return false
    } finally {
      if (requestEpoch === epoch) checking.value = false
    }
  }

  async function submit() {
    if (!canSubmit.value) return false
    const requestEpoch = ++epoch
    controller?.abort()
    controller = new AbortController()
    const requestScope = scopeKey()
    submitting.value = true
    actionError.value = ''
    try {
      if (isCultivation.value && services.submitAlgorithm) {
        const result = await services.submitAlgorithm(cultivationEnvelope(), controller.signal)
        if (requestEpoch !== epoch || requestScope !== scopeKey()) return false
        if (result.task_id) createdTaskId.value = result.task_id
        if (result.result_id) createdResultId.value = result.result_id
        if (result.status === 'blocked' || result.status === 'outcome_unconfirmed') actionError.value = result.reason_codes.map(submissionReason).join('；')
        return result.submitted
      }
      const dataAvailability = buildExpertDataAvailability(config.value, selectedAsset.value, hasAoi.value)
      if (isCultivation.value) {
        dataAvailability.has_soil_data = true
        dataAvailability.has_cultivation_data = true
      }
      const base = buildExpertCreatePayload(
        config.value,
        scope.value,
        dataAvailability,
        selectedAsset.value,
        doseMode.value,
        minimumRate.value,
        maximumRate.value,
      )
      const response = await services.createTask(cultivationCreatePayload(base), controller.signal)
      if (requestEpoch !== epoch || requestScope !== scopeKey()) return false
      if (response.batch_id) cultivationBatchId.value = response.batch_id
      if (response.child_tasks) cultivationChildTasks.value = response.child_tasks
      if (response.result_id) {
        createdResultId.value = response.result_id
        return true
      }
      if (response.registry_task_id) {
        createdTaskId.value = response.registry_task_id
        return true
      }
      actionError.value = '任务未创建；当前输入仍未通过受控检查。'
      return false
    } catch (cause) {
      if (requestEpoch !== epoch || (cause instanceof Error && cause.name === 'AbortError')) return false
      actionError.value = '任务未创建，请检查当前输入后重试。'
      return false
    } finally {
      if (requestEpoch === epoch) submitting.value = false
    }
  }

  function handoffQuery() {
    return toolHandoffQuery(config.value.key, {
      farmId: context.selection.farmId,
      fieldId: isCultivation.value
        ? selectedCultivationFieldIds.value[0] || context.selection.fieldId
        : context.selection.fieldId,
      seasonId: context.selection.seasonId,
      assetId: selectedAssetId.value,
      dose: doseMode.value,
      minimum: minimumRate.value,
      maximum: maximumRate.value,
    })
  }

  function openExistingTask() {
    const taskId = createdTaskId.value || recommendation.value?.existing_task_id
    if (taskId) {
      void router.push({
        name: ROUTE_NAMES.taskDetail,
        params: { taskId },
        query: handoffQuery(),
      })
    }
  }
  function openExistingResult() {
    const resultId = createdResultId.value || recommendation.value?.existing_result_id
    if (resultId) {
      void router.push({
        name: ROUTE_NAMES.resultDetail,
        params: { resultId },
        query: handoffQuery(),
      })
    }
  }

  watch(() => toValue(toolKey), () => {
    selectedAssetId.value = ''
    hasAoi.value = false
    doseMode.value = 'AUTO'
    minimumRate.value = null
    maximumRate.value = null
    resetCultivationState()
    void load()
  })
  watch(() => auth.requestEpoch, () => { void load() })
  watch(() => route.fullPath, () => { void restoreRouteContext() })
  watch(() => JSON.stringify([context.selection, selectedCultivationFieldIds.value, cultivationMode.value, cultivationInputs]), persistDraft)
  onMounted(() => { void load() })
  onBeforeUnmount(invalidate)

  return {
    config,
    context,
    workspace,
    healthLoading,
    availability,
    assetOptions,
    selectedAssetId,
    selectedAsset,
    hasAoi,
    doseMode,
    minimumRate,
    maximumRate,
    doseError,
    checking,
    submitting,
    actionError,
    recommendation,
    eligibility,
    createdTaskId,
    createdResultId,
    preflightMessage,
    canCheck,
    canSubmit,
    cultivationMode,
    selectedCultivationFieldIds,
    cultivationSamplingOptions,
    cultivationSamplingLoading,
    cultivationBindingSaving,
    cultivationInputs,
    cultivationInputsComplete,
    cultivationPreflight,
    cultivationBatchId,
    cultivationChildTasks,
    load,
    selectFarm,
    selectField,
    selectSeason,
    setCultivationMode,
    toggleCultivationField,
    bindCultivationSample,
    setCultivationInput,
    selectAsset,
    setAoi,
    setDoseMode,
    setMinimum,
    setMaximum,
    checkEligibility,
    cultivationSourceChanged,
    submit,
    openExistingTask,
    openExistingResult,
    invalidate,
  }
}
