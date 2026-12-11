<template>
  <div @focusin="revealWorkspaceControl" class="cultivation-workspace professional-tool-workspace product-workspace" data-tool-archetype="planning" data-context-policy="field-sampling-batch-contract" :data-selection-mode="mode">
    <div class="pw-context" aria-label="本次处理对象">
      <div class="pw-context-object"><small>农场 / 生产季</small><strong>{{ selectedFarm?.farm_name || '选择农场' }}<span>{{ selectedSeason?.season_name || '待选生产季' }}</span></strong></div>
      <span v-if="stage === 5 && batchId" class="pw-context-state">{{ childTasks.length }} 个田块 <small>已登记批次</small></span>
      <span v-else class="pw-context-state">{{ selectedFieldIds.length }} 个田块 <small>草稿自动保存在本机</small></span>
    </div>
    <nav class="pw-stage-nav" aria-label="栽培处方工作流进度"><button v-for="(label, index) in stageLabels" :key="label" type="button" :aria-current="stage === index + 1 ? 'step' : undefined" @click="stage = index + 1"><b>{{ index + 1 }}</b><span>{{ label }}</span></button></nav>
    <section v-if="stage === 1" id="cultivation-stage-scope" class="pw-panel">
      <header class="pw-panel-heading"><div><span class="pw-eyebrow">01 / 处方范围</span><h2>选择本次参与的田块</h2><p>先确定农场与生产季，再加入需要制定方案的田块。</p></div><span class="pw-tag pw-tag--neutral">草稿</span></header>
      <div class="pw-grid"><div class="pw-body pw-stack">
        <div class="pw-fields"><label class="pw-control"><span>农场</span><select aria-label="农场" :value="farmId" @change="emit('selectFarm', valueOf($event))"><option value="">请选择农场</option><option v-for="farm in farms" :key="farm.farm_id" :value="farm.farm_id">{{ farm.farm_name }}</option></select></label><label class="pw-control"><span>生产季</span><select aria-label="生产季" :value="seasonId" :disabled="!farmId || !selectedFieldIds.length" @change="emit('selectSeason', valueOf($event))"><option value="">先选田块，再选择生产季</option><option v-for="season in seasons" :key="season.season_id" :value="season.season_id">{{ season.season_name || season.year }}</option></select></label></div>
        <div class="pw-mode" role="radiogroup" aria-label="田块选择模式"><button type="button" role="radio" :aria-checked="mode === 'SINGLE_FIELD'" @click="emit('mode', 'SINGLE_FIELD')">单田块</button><button type="button" role="radio" :aria-checked="mode === 'MULTI_FIELD'" @click="emit('mode', 'MULTI_FIELD')">多田块</button></div>
        <input v-model="fieldQuery" class="pw-search" aria-label="筛选田块" placeholder="搜索田块名称或编号" />
        <div aria-label="可选田块"><div v-for="field in filteredFields" :key="field.field_id" class="pw-row pw-field-option" :class="{ 'is-selected': selectedFieldIds.includes(field.field_id) }"><div><strong>{{ field.field_name }}</strong><small>{{ field.field_code || '未登记编号' }} · {{ field.area_mu ?? '—' }} 亩</small></div><RouterLink class="pw-secondary" :to="`/fields/${encodeURIComponent(field.field_id)}`">查看田块</RouterLink><button type="button" :class="selectedFieldIds.includes(field.field_id) ? 'pw-danger' : 'pw-secondary'" :aria-pressed="selectedFieldIds.includes(field.field_id)" @click="emit('toggleField', field.field_id)">{{ selectedFieldIds.includes(field.field_id) ? '移出本次' : '加入本次' }}</button></div><p v-if="!filteredFields.length" class="pw-muted">当前没有匹配的授权田块。</p></div>
      </div><aside class="pw-inset"><h3>本次范围</h3><dl class="pw-facts"><div><dt>已选田块</dt><dd><strong>{{ selectedFieldIds.length }}</strong> 个</dd></div><div><dt>选中面积</dt><dd>{{ selectedArea }} 亩</dd></div><div><dt>生产季</dt><dd>{{ selectedSeason?.season_name || '尚未选择' }}</dd></div></dl><p class="pw-muted" style="margin-top:24px">查看田块不会改变本次选择。多田块使用同一农场、同一生产季的独立采样记录。</p></aside></div>
      <footer class="pw-actions"><p>范围确定后，逐田核对有效采样绑定。</p><button class="pw-primary" type="button" :disabled="!contextReady" @click="stage = 2">下一步 · 采样绑定</button></footer>
    </section>
    <section v-else-if="stage === 2" id="cultivation-stage-sampling" class="pw-panel">
      <header class="pw-panel-heading"><div><span class="pw-eyebrow">02 / 采样绑定</span><h2>逐田核对土壤实测数据</h2><p>每个田块使用一份已保存的采样记录，六项指标缺一不可。</p></div><span class="pw-tag" :class="{ 'pw-tag--blocked': !bindingsReady }">{{ bindingsReady ? '绑定已齐 · 待预检' : `${blockedCount} 个田块待处理` }}</span></header>
      <div v-if="currentRow" class="pw-binding"><nav class="pw-field-rail" aria-label="本次田块"><button v-for="row in readinessRows" :key="row.field.field_id" type="button" :aria-current="currentRow.field.field_id === row.field.field_id" @click="currentField = row.field.field_id"><strong>{{ row.field.field_name }}</strong><small>{{ row.status === 'BOUND_VALID' ? '已绑定采样' : '待绑定 / 核对' }}</small></button></nav>
        <div class="pw-body pw-stack"><div><h3>{{ currentRow.field.field_name }}</h3><p class="pw-muted">六项土壤指标 · 只读实测值</p></div><dl class="pw-metrics"><div v-for="metric in soilMetrics" :key="metric.key" :class="{ 'is-missing': soilValue(metric.key) === '—' }"><dt>{{ metric.label }}</dt><dd>{{ soilValue(metric.key) }}<small>{{ metric.unit }}</small></dd></div></dl><div v-if="!currentRow.candidate" class="pw-notice"><strong>这块田尚未绑定采样数据</strong><p>请选择右侧有效记录并保存。移动端可展开“采样来源与绑定”。</p></div><p v-if="currentRow.blocker" class="pw-notice">{{ currentRow.blocker }}</p><button class="pw-secondary pw-source-toggle" type="button" :aria-expanded="sourceOpen" @click="sourceOpen = !sourceOpen">采样来源与绑定</button></div>
        <aside class="pw-inset pw-source-drawer" :class="{ 'is-open': sourceOpen }" @keydown.esc="sourceOpen = false"><header class="pw-drawer-heading"><div><small>来源与溯源</small><h3>采样来源与绑定</h3></div><button class="pw-drawer-close pw-source-toggle" type="button" aria-label="关闭采样来源" @click="sourceOpen = false"><X :size="19" /></button></header><div class="pw-stack"><label class="pw-control"><span>有效采样记录</span><select aria-label="有效采样记录" v-model="sampleChoice" :disabled="samplingLoading[currentRow.field.field_id] || bindingSaving[currentRow.field.field_id]"><option value="">请选择记录</option><option v-for="candidate in currentRow.options?.candidates || []" :key="candidate.sampling_point_id" :value="candidate.sampling_point_id" :disabled="candidate.status !== 'VALID'">{{ candidate.sample_code }} · {{ candidate.sampled_at || '日期未登记' }}{{ candidate.status === 'VALID' ? '' : ' · 数据不完整' }}</option></select></label><button :class="bindingsReady ? 'pw-secondary' : 'pw-primary'" type="button" :disabled="!sampleChoice || bindingSaving[currentRow.field.field_id]" @click="emit('bindSample', currentRow.field.field_id, sampleChoice)">{{ bindingSaving[currentRow.field.field_id] ? '正在保存…' : '绑定采样数据' }}</button><dl class="pw-facts"><div><dt>当前绑定</dt><dd>{{ currentRow.options?.current_binding_id || '尚未保存' }}</dd></div><div><dt>来源记录</dt><dd>{{ currentRow.candidate?.sample_code || '待绑定' }}</dd></div><div><dt>采样日期</dt><dd>{{ currentRow.candidate?.sampled_at || '尚未登记' }}</dd></div><div><dt>来源文件</dt><dd>{{ sourceName(currentRow.candidate?.source_file) }}</dd></div></dl></div></aside></div>
      <div v-else class="pw-body pw-notice">请先选择田块和生产季。<button class="pw-secondary" type="button" @click="stage = 1">返回范围</button></div>
      <footer class="pw-actions"><p>{{ bindingsReady ? '采样绑定已齐，仍需服务端预检。' : '继续填写不会将缺失绑定标记为完成。' }}</p><button class="pw-secondary" type="button" @click="stage = 1">返回</button><button :class="bindingsReady ? 'pw-primary' : 'pw-secondary'" type="button" @click="stage = 3">{{ bindingsReady ? '下一步 · 方案输入' : '继续填写后续信息' }}</button></footer>
    </section>
    <section v-else-if="stage === 3" id="cultivation-stage-inputs" class="pw-panel"><header class="pw-panel-heading"><div><span class="pw-eyebrow">03 / 方案输入</span><h2>确认产量目标与种子条件</h2><p>以下共享输入应用于本次所有田块。土壤实测值仍使用各田独立绑定。</p></div><span class="pw-tag pw-tag--neutral">共享输入 · {{ selectedFieldIds.length }} 田块</span></header><div class="pw-grid"><div class="pw-body pw-stack"><div v-for="group in inputGroups" :key="group.title" class="pw-stack pw-input-group"><h3>{{ group.title }}</h3><div class="pw-fields"><label v-for="input in group.items" :key="input.key" class="pw-control"><span>{{ input.label }} <small>{{ input.required ? '·' : '可选' }}</small></span><span class="pw-number"><input type="number" :min="input.min" :max="input.max" :step="input.step" :value="inputValue(input.key)" :placeholder="input.required ? '填写明确的业务值' : '未填写时按算法合同处理'" @input="emit('input', input.key, valueOf($event))" /><small>{{ input.unit }}</small></span></label></div></div></div><aside class="pw-inset"><h3>逐田事实 · 登记来源</h3><SourceAuthorityControl v-if="seasonId" kind="planting" :resource-id="seasonId" :locked="submitting || Boolean(childTasks.length)" @changed="emit('sourceChanged')" /><WeatherAuthorityControl v-for="fieldId in selectedFieldIds" :key="`${seasonId}:${fieldId}`" :season-id="seasonId || ''" :field-id="fieldId" :field-name="fields.find(field => field.field_id === fieldId)?.field_name || fieldId" :locked="submitting || Boolean(childTasks.length)" @changed="emit('sourceChanged')" /><dl class="pw-facts"><div><dt>生产季</dt><dd>{{ selectedSeason?.season_name || '待选择' }}</dd></div><div><dt>品种</dt><dd>{{ selectedSeason?.variety_name || '未登记' }}</dd></div><div><dt>播种日期</dt><dd>{{ selectedSeason?.sowing_date || '未登记' }}</dd></div><div><dt>土壤数据</dt><dd>分别读取各田已绑定采样</dd></div></dl><button class="pw-secondary" type="button" style="margin-top:24px" @click="stage = 2">去修改采样绑定</button><p class="pw-muted" style="margin-top:16px">输入变化后，旧预检立即失效。不得用生产季名称推断栽培制度。</p></aside></div><footer class="pw-actions"><p>{{ inputsComplete ? '共享输入已填写，下一步重新核验全部田块。' : '请填写必填值，也可在下一步查看阻断原因。' }}</p><button type="button" class="pw-secondary" @click="stage = 2">返回</button><button type="button" class="pw-primary" @click="stage = 4">下一步 · 整批预检</button></footer></section>
    <section v-else-if="stage === 4" id="cultivation-stage-preflight" class="pw-panel pw-preflight">
      <header class="pw-panel-heading"><div><span class="pw-eyebrow">04 / 服务端预检</span><h2>{{ checking ? '正在核验全部田块' : preflight ? '查看整批预检结果' : '确认整批提交条件' }}</h2><p>重新检查权限、范围、采样绑定、六项土壤数据和共享输入。任一阻断都不会创建子任务。</p></div><span class="pw-tag" :class="{ 'pw-tag--blocked': !canSubmit }">{{ canSubmit ? '允许提交' : '暂不能提交' }}</span></header>
      <div v-if="preflight" class="pw-readiness-strip">
        <div class="pw-readiness-lead"><CircleAlert :size="22" v-if="!canSubmit" /><CircleCheck :size="22" v-else /><strong>{{ canSubmit ? '全部田块满足提交条件' : '整批提交已阻断' }}</strong></div>
        <dl><div><dt>已选田块</dt><dd>{{ preflight.selected_count }}</dd></div><div><dt>数据通过</dt><dd>{{ preflight.ready_count }}</dd></div><div class="is-attention"><dt>待修正</dt><dd>{{ preflight.blocked_count }}</dd></div></dl>
      </div>
      <div class="pw-grid pw-review-grid"><div class="pw-body pw-stack">
        <div v-if="!preflight" class="pw-notice"><strong>{{ hadPreflight ? '输入已改变，旧预检已失效' : '尚未完成服务端预检' }}</strong><p>检查后才可判断是否允许整批提交。</p></div>
        <div class="pw-section-caption"><h3>逐田核验</h3><span>先处理数据缺项，再核对执行边界</span></div>
        <div v-for="row in readinessRows" :key="row.field.field_id" class="pw-row pw-blocker-row">
          <span class="pw-status-node" :class="{ 'is-ready': row.eligible }"><CircleCheck v-if="row.eligible" :size="18" /><CircleAlert v-else :size="18" /></span>
          <div class="pw-row-copy"><strong>{{ row.field.field_name }}</strong><small>{{ row.blocker || (row.status === 'BOUND_VALID' ? '采样已绑定，等待最终核验' : '缺少有效采样绑定') }}</small></div>
          <span class="pw-tag" :class="{ 'pw-tag--blocked': !row.eligible }">{{ row.eligible ? '数据通过' : '待修正' }}</span><button class="pw-secondary" type="button" @click="currentField = row.field.field_id; stage = row.blocker.includes('处方输入') ? 3 : 2">查看并修正</button>
        </div>
        <p v-if="actionError" role="alert" class="pw-notice">{{ actionError }}</p>
      </div><aside class="pw-inset pw-authority"><span class="pw-eyebrow">执行边界</span><h3>{{ canSubmit ? '可以进入整批执行' : '仍需确认权威来源' }}</h3><p>{{ eligibility?.message || '栽培制度与算法 plantingSystem 的受控映射尚未确认，暂不能执行。' }}</p><div class="pw-authority-foot"><CircleAlert :size="17" /><small>数据缺项和执行边界均解除后，才可提交。</small></div></aside></div>
      <footer class="pw-actions"><p>{{ preflightMessage }}</p><button type="button" class="pw-secondary" @click="stage = 3">返回修改输入</button><button type="button" class="pw-primary" :disabled="!canCheck || checking" @click="emit('check')">{{ checking ? '正在检查…' : preflight ? '重新预检' : '检查全部田块' }}</button><button type="button" class="pw-secondary" :disabled="!canSubmit || submitting" @click="emit('submit'); stage = 5">提交并生成方案</button></footer>
    </section>
    <section v-else id="cultivation-stage-execution" class="pw-panel">
      <header class="pw-panel-heading"><div><span class="pw-eyebrow">05 / 执行交接</span><h2>{{ batchPartial ? '部分田块完成，请查看独立结果' : childTasks.length ? '逐田块任务与结果' : '等待整批提交' }}</h2><p>每个田块独立保留任务和结果；已受理、排队与已完成分别显示。</p></div><span class="pw-tag" :class="{ 'pw-tag--blocked': batchPartial }">{{ batchPartial ? '部分完成' : childTasks.length ? '已创建任务' : '尚未提交' }}</span></header>
      <div v-if="childTasks.length" class="pw-batch-summary"><div><small>本批田块</small><strong>{{ childTasks.length }}</strong></div><div v-for="item in executionSummary" :key="item.label" :class="item.tone"><small>{{ item.label }}</small><strong>{{ item.count }}</strong></div></div>
      <div class="pw-body pw-stack">
        <div v-for="child in childTasks" :key="child.registry_task_id" class="pw-row pw-execution-row" :class="{ 'is-failed': ['failed','error'].includes(child.status), 'is-success': ['success','finished','result_ingested'].includes(child.status) }">
          <div class="pw-row-copy"><strong>{{ fieldName(child.field_id) }}</strong><small>{{ child.error_message ? '该田块执行未完成，请查看任务详情核对原因。' : '独立任务与来源记录' }}</small></div>
          <span class="pw-tag" :class="{ 'pw-tag--blocked': ['failed','error'].includes(child.status) }">{{ childStatus(child.status) }}</span>
          <RouterLink :class="child.result_id ? 'pw-secondary' : 'pw-primary'" :to="`/tasks/${encodeURIComponent(child.registry_task_id)}`">查看任务</RouterLink><RouterLink v-if="child.result_id" class="pw-primary" :to="`/results/${encodeURIComponent(child.result_id)}`">打开结果</RouterLink>
        </div>
        <p v-if="!childTasks.length" class="pw-notice">尚未创建任务。先完成整批预检；存在阻断时不能执行。</p>
        <details v-if="batchId" class="pw-provenance"><summary>批次与来源记录</summary><p>父批次 · {{ batchId }}</p></details>
        <p class="pw-muted">结果页仅展示实际存在的 JSON、PDF 和其他产物。下载不代表已下发农机或云端。</p>
      </div><footer class="pw-actions"><button class="pw-secondary" type="button" @click="stage = 4">返回预检</button></footer>
    </section>
  </div>
</template>

<script setup lang="ts">
import SourceAuthorityControl from './SourceAuthorityControl.vue'
import WeatherAuthorityControl from './WeatherAuthorityControl.vue'
import { revealWorkspaceControl } from './workspaceFocus'
import { computed, ref, watch } from 'vue'
import { X, CircleAlert, CircleCheck } from '@lucide/vue'
import { RouterLink } from 'vue-router'
import type { ExpertEligibilityPresentation } from '@/domain/expert'
import type { CultivationInputKey, CultivationSelectionMode } from '@/presentation/composables/useExpertTool'
import type {
  CultivationBatchPreflight,
  CultivationChildTaskState,
  CultivationExecutionInputs,
  CultivationSamplingOptionsResponse,
  CultivationSamplingStatus,
} from '@/types/agentAlgorithmTools'
import type { Farm, Field, GrowingSeason } from '@/types/imagery'
const props = withDefaults(defineProps<{
  farms: Farm[]
  fields: Field[]
  seasons: GrowingSeason[]
  farmId: string
  fieldId: string
  seasonId: string
  mode: CultivationSelectionMode
  selectedFieldIds: string[]
  samplingOptions: Record<string, CultivationSamplingOptionsResponse>
  samplingLoading: Record<string, boolean>
  bindingSaving: Record<string, boolean>
  inputs: CultivationExecutionInputs
  inputsComplete: boolean
  preflight?: CultivationBatchPreflight | null
  childTasks?: CultivationChildTaskState[]
  batchId?: string
  eligibility?: ExpertEligibilityPresentation | null
  preflightMessage?: string
  actionError?: string
  actionLabel: string
  canCheck: boolean
  canSubmit: boolean
  checking?: boolean
  submitting?: boolean
  hasExistingTask?: boolean
  hasExistingResult?: boolean
  createdTask?: boolean
  createdResult?: boolean
}>(), {
  preflight: null,
  childTasks: () => [],
  batchId: '',
  eligibility: null,
  preflightMessage: '',
  actionError: '',
  checking: false,
  submitting: false,
  hasExistingTask: false,
  hasExistingResult: false,
  createdTask: false,
  createdResult: false,
})

const emit = defineEmits<{
  (event: 'selectFarm', value: string): void
  (event: 'selectSeason', value: string): void
  (event: 'mode', value: CultivationSelectionMode): void
  (event: 'toggleField', value: string): void
  (event: 'bindSample', fieldId: string, samplingPointId: string): void
  (event: 'input', key: CultivationInputKey, value: string): void
  (event: 'sourceChanged'): void; (event: 'check'): void
  (event: 'submit'): void
  (event: 'task'): void
  (event: 'result'): void
}>()

const selectedFarm = computed(() => props.farms.find(item => item.farm_id === props.farmId) ?? null)
const stage = ref(1)
const stageLabels = ['范围', '采样绑定', '方案输入', '整批预检', '执行交接']
const fieldQuery = ref('')
const currentField = ref('')
const sampleChoice = ref('')
const sourceOpen = ref(false)
const hadPreflight = ref(false)
const filteredFields = computed(() => props.fields.filter(f => `${f.field_name} ${f.field_code}`.includes(fieldQuery.value.trim())))
const selectedArea = computed(() => props.fields.filter(f => props.selectedFieldIds.includes(f.field_id)).reduce((sum, f) => sum + (f.area_mu || 0), 0).toFixed(1))
const currentRow = computed(() => readinessRows.value.find(r => r.field.field_id === currentField.value) || readinessRows.value[0])
const soilMetrics = [{key:'ph',label:'酸碱度',unit:'pH'},{key:'organic_matter_g_kg',label:'有机质',unit:'g/kg'},{key:'total_n_g_kg',label:'全氮',unit:'g/kg'},{key:'alkali_hydrolyzable_n_mg_kg',label:'碱解氮',unit:'mg/kg'},{key:'available_p_mg_kg',label:'有效磷',unit:'mg/kg'},{key:'available_k_mg_kg',label:'速效钾',unit:'mg/kg'}]
const inputGroups = computed(() => [{title:'产量与密度',items:inputDefinitions.filter(i => ['target_yield_kg_per_mu','optimal_density_plants_m2'].includes(i.key))},{title:'种子与出苗',items:inputDefinitions.filter(i => !['target_yield_kg_per_mu','optimal_density_plants_m2'].includes(i.key))}])
const batchPartial = computed(() => props.childTasks.some(t => ['success','finished','result_ingested'].includes(t.status)) && props.childTasks.some(t => ['failed','error'].includes(t.status)))
const executionSummary = computed(() => [
  {label:'已完成',tone:'is-success',count:props.childTasks.filter(t => ['success','finished','result_ingested'].includes(t.status)).length},
  {label:'失败',tone:'is-attention',count:props.childTasks.filter(t => ['failed','error'].includes(t.status)).length},
  {label:'运行中',tone:'is-running',count:props.childTasks.filter(t => t.status === 'running').length},
  {label:'等待执行',tone:'',count:props.childTasks.filter(t => ['queued','accepted','registered'].includes(t.status)).length},
].filter(item => item.count > 0))
watch(() => props.preflight, value => { if (value) hadPreflight.value = true })
watch(() => props.childTasks.length, count => { if (count) stage.value = 5 })
function soilValue(key: string) { return (currentRow.value?.candidate?.values as Record<string,number|null> | undefined)?.[key] ?? '—' }
function sourceName(value?: string | null) { return value?.split(/[\\/]/).pop() || '尚未登记' }
const selectedSeason = computed(() => props.seasons.find(item => item.season_id === props.seasonId) ?? null)
const serverRows = computed(() => new Map((props.preflight?.fields || []).map(item => [item.field_id, item])))
const readinessRows = computed(() => props.selectedFieldIds.filter(id => props.fields.some(f => f.field_id === id)).map(fieldId => {
  const field = props.fields.find(item => item.field_id === fieldId)!
  const options = props.samplingOptions[fieldId]
  const server = serverRows.value.get(fieldId)
  const candidate = options?.candidates.find(
    item => item.sampling_point_id === options.current_sampling_point_id,
  ) ?? null
  const status: CultivationSamplingStatus = server?.status
    ?? (candidate?.status === 'VALID' ? 'BOUND_VALID' : candidate ? 'INVALID' : 'MISSING')
  const blocker = server?.blocker_codes.length
    ? server.blocker_codes.map(blockerLabel).join('；')
    : candidate?.blocker_codes.length
      ? candidate.blocker_codes.map(blockerLabel).join('；')
      : ''
  return {
    field,
    options,
    server,
    candidate,
    status,
    eligible: Boolean(server?.eligible),
    isBlocked: Boolean(server && !server.eligible) || status !== 'BOUND_VALID',
    blocker,
  }
}))
watch(() => currentRow.value?.options?.current_sampling_point_id, value => { sampleChoice.value = value || '' })
const blockedCount = computed(() => props.preflight?.blocked_count ?? readinessRows.value.filter(row => row.status !== 'BOUND_VALID').length)
const bindingsReady = computed(() => Boolean(props.selectedFieldIds.length) && readinessRows.value.every(row => row.status === 'BOUND_VALID'))
const contextReady = computed(() => Boolean(props.farmId && props.seasonId && props.selectedFieldIds.length))
const inputDefinitions: Array<{ key: CultivationInputKey; label: string; unit: string; min: string; max?: string; step: string; placeholder: string; required: boolean }> = [
  { key: 'target_yield_kg_per_mu', label: '目标产量', unit: 'kg/亩', min: '1', step: '1', placeholder: '例如 650', required: true },
  { key: 'seed_purity_percent', label: '种子纯度', unit: '%', min: '0.01', max: '100', step: '0.1', placeholder: '例如 98', required: true },
  { key: 'germination_rate_percent', label: '发芽率', unit: '%', min: '0.01', max: '100', step: '0.1', placeholder: '例如 92', required: true },
  { key: 'emergence_rate_percent', label: '出苗率', unit: '%', min: '0.01', max: '100', step: '0.1', placeholder: '例如 88', required: true },
  { key: 'thousand_grain_weight_g', label: '千粒重', unit: 'g', min: '0.01', step: '0.1', placeholder: '例如 27.5', required: true },
  { key: 'optimal_density_plants_m2', label: '目标密度', unit: '株/m²', min: '0.01', step: '0.1', placeholder: '可选', required: false },
]

function valueOf(event: Event) {
  return (event.target as HTMLInputElement | HTMLSelectElement).value
}
function inputValue(key: CultivationInputKey) {
  return props.inputs[key] ?? ''
}
function fieldName(fieldId: string) {
  return props.fields.find(item => item.field_id === fieldId)?.field_name || fieldId
}
function blockerLabel(code: string) {
  if (code === 'SAMPLING_BINDING_MISSING') return '缺少采样绑定'
  if (code === 'SAMPLING_BINDING_AMBIGUOUS') return '存在多个候选，尚未明确选择'
  if (code === 'SAMPLING_SELECTION_REQUIRED') return '尚未确认采样记录'
  if (code.startsWith('SAMPLE_VALUE_MISSING:')) return `采样缺少${sampleFieldLabel(code.split(':')[1])}`
  if (code.startsWith('CULTIVATION_INPUT_MISSING:')) return `处方输入缺少${cultivationInputLabel(code.split(':')[1])}`
  return '存在未满足的核验条件'
}
function sampleFieldLabel(key = '') {
  return ({
    ph: '酸碱度',
    organic_matter_g_kg: '有机质',
    total_n_g_kg: '全氮',
    alkali_hydrolyzable_n_mg_kg: '碱解氮',
    available_p_mg_kg: '有效磷',
    available_k_mg_kg: '速效钾',
  } as Record<string, string>)[key] || '必要指标'
}
function cultivationInputLabel(key = '') {
  return ({
    target_yield_kg_per_mu: '目标产量',
    seed_purity_percent: '种子纯度',
    germination_rate_percent: '发芽率',
    emergence_rate_percent: '出苗率',
    thousand_grain_weight_g: '千粒重',
  } as Record<string, string>)[key] || '必要项目'
}
function childStatus(status: string) {
  if (['success', 'finished', 'result_ingested'].includes(status)) return '已完成'
  if (['failed', 'error'].includes(status)) return '失败'
  if (status === 'cancelled') return '已取消'
  if (status === 'cancellation_requested') return '取消已请求'
  if (status === 'outcome_unconfirmed') return '结果尚未确认'
  if (['queued','accepted','registered'].includes(status)) return '已受理 · 等待执行'
  return '处理中'
}
</script>
<style src="./product-workspace.css"></style>
