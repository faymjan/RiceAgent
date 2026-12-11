<template>
  <section class="operation-page">
    <div class="section-head">
      <div>
        <span>Production Records</span>
        <h2>农事记录</h2>
        <p>记录播种、移栽、灌溉、除草、病虫害防治、生育期观察等真实生产过程。施肥记录和产量记录后续将单独维护。</p>
      </div>
      <button type="button" class="primary-btn" @click="startCreate">新增农事记录</button>
    </div>

    <div class="boundary-note">
      <strong>边界说明</strong>
      <span>农事记录只记录真实发生的生产作业；栽培方案不是农事记录，算法分析结果只能作为参考来源，不表示算法自动执行农事。正式施肥记录在施肥记录模块单独维护。</span>
    </div>

    <div class="filter-panel">
      <label>
        <span>农场</span>
        <input v-model="filters.farm_id" placeholder="选择授权农场" />
      </label>
      <label>
        <span>田块</span>
        <input v-model="filters.field_id" placeholder="选择田块" />
      </label>
      <label>
        <span>种植季</span>
        <input v-model="filters.season_id" placeholder="选择种植季" />
      </label>
      <label>
        <span>农事类型</span>
        <select v-model="filters.operation_type">
          <option value="">全部类型</option>
          <option v-for="type in operationTypes" :key="type" :value="type">{{ type }}</option>
        </select>
      </label>
      <label>
        <span>开始日期</span>
        <input v-model="filters.date_from" type="date" />
      </label>
      <label>
        <span>结束日期</span>
        <input v-model="filters.date_to" type="date" />
      </label>
      <div class="filter-actions">
        <button type="button" @click="loadRecords">查询</button>
        <button type="button" class="ghost-btn" @click="resetFilters">清空</button>
      </div>
    </div>

    <div v-if="formVisible" class="form-panel">
      <div class="form-head">
        <div>
          <span>{{ editingRecord ? '编辑记录' : '新建记录' }}</span>
          <h3>{{ editingRecord ? '编辑农事记录' : '新增农事记录' }}</h3>
        </div>
        <button type="button" class="icon-btn" @click="closeForm">×</button>
      </div>

      <div class="form-grid">
        <label>
          <span>农场 *</span>
          <input v-model="form.farm_id" :disabled="Boolean(editingRecord)" placeholder="选择授权农场" />
        </label>
        <label>
          <span>田块 *</span>
          <input v-model="form.field_id" :disabled="Boolean(editingRecord)" placeholder="选择田块" />
        </label>
        <label>
          <span>种植季</span>
          <input v-model="form.season_id" placeholder="选择种植季" />
        </label>
        <label>
          <span>农事类型 *</span>
          <select v-model="form.operation_type">
            <option value="">请选择农事类型</option>
            <option v-for="type in operationTypes" :key="type" :value="type">{{ type }}</option>
          </select>
        </label>
        <label>
          <span>发生日期 *</span>
          <input v-model="form.operation_date" type="date" />
        </label>
        <label>
          <span>生育阶段</span>
          <input v-model="form.crop_stage" placeholder="例如 分蘖期、拔节期" />
        </label>
        <label class="wide">
          <span>标题 *</span>
          <input v-model="form.title" placeholder="例如 分蘖期浅水灌溉" />
        </label>
        <label>
          <span>操作方式</span>
          <input v-model="form.operation_method" placeholder="例如 人工除草、泵站灌溉" />
        </label>
        <label>
          <span>使用材料</span>
          <input v-model="form.materials_used" placeholder="种子、药剂、机械或水源摘要" />
        </label>
        <label>
          <span>目标问题</span>
          <input v-model="form.target_problem" placeholder="例如 杂草、病虫害、缺水" />
        </label>
        <label>
          <span>天气情况</span>
          <input v-model="form.weather_condition" placeholder="例如 晴、阴、小雨" />
        </label>
        <label>
          <span>影响面积</span>
          <input v-model="form.area_affected_mu" type="number" min="0" step="0.01" placeholder="亩" />
        </label>
        <label>
          <span>操作人</span>
          <input v-model="form.operator_name" placeholder="记录人或操作人" />
        </label>
        <label class="wide">
          <span>田间观察</span>
          <textarea v-model="form.observed_condition" rows="3" placeholder="记录操作前后的田间观察"></textarea>
        </label>
        <label class="wide">
          <span>详细说明</span>
          <textarea v-model="form.description" rows="3" placeholder="补充说明真实发生的农事过程"></textarea>
        </label>
        <label class="wide">
          <span>附件摘要</span>
          <textarea v-model="form.attachments_summary" rows="2" placeholder="例如 现场照片 2 张；本轮不做复杂附件上传"></textarea>
        </label>
        <label>
          <span>来源类型</span>
          <select v-model="form.source_type">
            <option value="manual">人工记录</option>
            <option value="imported">导入资料</option>
            <option value="algorithm_suggested">参考算法建议</option>
            <option value="expert_reviewed">专家复核</option>
          </select>
        </label>
        <label>
          <span>关联算法任务</span>
          <input v-model="form.related_algorithm_task_id" placeholder="可选算法任务追踪信息" />
        </label>
        <label>
          <span>参考的分析结果</span>
          <input v-model="form.related_result_id" placeholder="参考的分析结果" />
        </label>
        <label>
          <span>关联来源资料</span>
          <input v-model="form.related_source_id" placeholder="可选来源资料编号" />
        </label>
      </div>

      <div v-if="form.operation_type === fertilizerReferenceType" class="fertilizer-note">
        正式施肥记录将在施肥记录模块单独维护；这里仅保存农事事件摘要或关联说明，不替代施肥记录主表。
      </div>
      <div v-if="form.related_result_id" class="result-note">
        关联算法结果只表示记录时参考过该结果，不表示算法自动执行了农事操作，也不生成处方。
      </div>
      <div v-if="formError" class="error-panel">{{ formError }}</div>
      <div class="form-actions">
        <button type="button" class="primary-btn" :disabled="saving || !canSubmit" @click="submitForm">
          {{ saving ? '保存中…' : editingRecord ? '保存修改' : '创建记录' }}
        </button>
        <button type="button" class="ghost-btn" @click="closeForm">取消</button>
      </div>
    </div>

    <div class="list-panel">
      <div class="card-head">
        <div>
          <h3>农事记录列表</h3>
        <p>共 {{ records.total }} 条记录。列表优先展示作业日期、农场、田块、种植季、作业内容、负责人和是否参考分析结果。</p>
        </div>
        <button type="button" @click="loadRecords">刷新</button>
      </div>

      <div v-if="loading" class="empty-panel">正在读取农事记录…</div>
      <div v-else-if="errorMessage" class="empty-panel error-panel">{{ errorMessage }}</div>
      <div v-else-if="records.items.length === 0" class="empty-panel">暂无农事记录，可新增一条真实生产事件。</div>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>日期</th>
              <th>农场</th>
              <th>田块</th>
              <th>种植季</th>
              <th>农事类型</th>
              <th>生育阶段</th>
              <th>作业内容</th>
              <th>负责人</th>
              <th>参考分析</th>
              <th>来源</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="record in records.items" :key="record.operation_id">
              <td>{{ formatDate(record.operation_date) }}</td>
              <td>{{ displayFarmLabel(record) }}</td>
              <td class="secondary-cell">
                <strong>{{ displayFieldLabel(record) }}</strong>
              </td>
              <td>{{ displaySeasonLabel(record) }}</td>
              <td>
                <span class="status-pill" :class="record.operation_type === fertilizerReferenceType ? 'warning' : 'info'">
                  {{ operationTypeDisplay(record.operation_type) }}
                </span>
              </td>
              <td>{{ record.crop_stage || '未登记' }}</td>
              <td class="primary-cell">
                <strong>{{ record.title }}</strong>
                <span>{{ record.description || '暂无详细说明' }}</span>
              </td>
              <td>{{ record.operator_name || record.created_by }}</td>
              <td>{{ displayTrustedResultLabel(record.related_result_id) }}</td>
              <td>{{ sourceLabel(record.source_type) }}</td>
              <td>{{ reviewLabel(record.review_status) }}</td>
              <td class="action-cell">
                <button type="button" @click="toggleDetail(record)">{{ detailRecord?.operation_id === record.operation_id ? '收起' : '详情' }}</button>
                <button type="button" @click="startEdit(record)">编辑</button>
                <button type="button" class="danger-btn" @click="archiveRecord(record)">归档</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <article v-if="detailRecord" class="detail-panel">
        <div>
          <span>记录详情</span>
          <h4>{{ detailRecord.title }}</h4>
          <p>{{ detailRecord.description || '暂无详细说明。' }}</p>
        </div>
        <dl>
          <div><dt>操作方式</dt><dd>{{ detailRecord.operation_method || '未登记' }}</dd></div>
          <div><dt>使用材料</dt><dd>{{ detailRecord.materials_used || '未登记' }}</dd></div>
          <div><dt>目标问题</dt><dd>{{ detailRecord.target_problem || '未登记' }}</dd></div>
          <div><dt>田间观察</dt><dd>{{ detailRecord.observed_condition || '未登记' }}</dd></div>
          <div><dt>天气情况</dt><dd>{{ detailRecord.weather_condition || '未登记' }}</dd></div>
          <div><dt>影响面积</dt><dd>{{ formatArea(detailRecord.area_affected_mu) }}</dd></div>
          <div><dt>附件摘要</dt><dd>{{ detailRecord.attachments_summary || '未登记' }}</dd></div>
          <div><dt>关联算法任务</dt><dd>{{ detailRecord.related_algorithm_task_id ? '已关联算法任务' : '未关联' }}</dd></div>
          <div><dt>参考的分析结果</dt><dd>{{ displayTrustedResultLabel(detailRecord.related_result_id) }}</dd></div>
          <div><dt>关联来源资料</dt><dd>{{ detailRecord.related_source_id || '未关联' }}</dd></div>
        </dl>
        <details class="trace-panel">
          <summary>追溯信息</summary>
          <dl>
            <div><dt>农事记录追踪编号</dt><dd>{{ displayTraceValue(detailRecord.operation_id) }}</dd></div>
            <div><dt>农场授权范围追踪信息</dt><dd>{{ displayTraceValue(detailRecord.farm_id) }}</dd></div>
            <div><dt>田块授权范围追踪信息</dt><dd>{{ displayTraceValue(detailRecord.field_id) }}</dd></div>
            <div><dt>种植季授权范围追踪信息</dt><dd>{{ displayTraceValue(detailRecord.season_id) }}</dd></div>
            <div><dt>算法任务追踪编号</dt><dd>{{ displayTraceValue(detailRecord.related_algorithm_task_id) }}</dd></div>
            <div><dt>参考的分析结果编号</dt><dd>{{ displayTraceValue(detailRecord.related_result_id) }}</dd></div>
          </dl>
        </details>
      </article>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import {
  createFarmOperation,
  deleteFarmOperation,
  listFarmOperations,
  updateFarmOperation,
} from '@/api/farmOperations'
import { ApiRequestError } from '@/api/client'
import {
  displayFarmLabel,
  displayFieldLabel,
  displaySeasonLabel,
  displayTraceValue,
  displayTrustedResultLabel,
} from '@/utils/displayLabels'
import type {
  FarmOperationRecord,
  FarmOperationRecordCreate,
  FarmOperationRecordListResponse,
  FarmOperationRecordQuery,
  FarmOperationRecordUpdate,
} from '@/types/farmOperation'
import type { ConsoleScopeFilters } from '@/types/consoleScope'
import { operationTypeDisplay } from '@/adapters/farmPresentation'

interface OperationFormState {
  farm_id: string
  field_id: string
  season_id: string
  crop_stage: string
  operation_type: string
  operation_date: string
  title: string
  description: string
  operation_method: string
  materials_used: string
  target_problem: string
  observed_condition: string
  weather_condition: string
  area_affected_mu: string
  operator_name: string
  attachments_summary: string
  source_type: 'manual' | 'imported' | 'algorithm_suggested' | 'expert_reviewed'
  related_algorithm_task_id: string
  related_result_id: string
  related_source_id: string
}

const fertilizerReferenceType = '施肥事件引用'
const operationTypes = [
  '播种',
  '移栽',
  '直播',
  '灌溉',
  '排水',
  '晒田',
  '除草',
  '病虫害防治',
  fertilizerReferenceType,
  '生育期观察',
  '异常事件',
  '收获前管理',
  '其他',
]

const props = withDefaults(defineProps<{
  scopeFilters?: ConsoleScopeFilters
}>(), {
  scopeFilters: () => ({}),
})

const filters = reactive<FarmOperationRecordQuery>({
  farm_id: '',
  field_id: '',
  season_id: '',
  operation_type: '',
  date_from: '',
  date_to: '',
  limit: 50,
  offset: 0,
})
const records = ref<FarmOperationRecordListResponse>({ items: [], total: 0, limit: 50, offset: 0 })
const loading = ref(false)
const saving = ref(false)
const errorMessage = ref('')
const formError = ref('')
const formVisible = ref(false)
const editingRecord = ref<FarmOperationRecord | null>(null)
const detailRecord = ref<FarmOperationRecord | null>(null)

const form = reactive<OperationFormState>(emptyForm())
const canSubmit = computed(() => Boolean(
  form.farm_id.trim() &&
  form.field_id.trim() &&
  form.operation_type.trim() &&
  form.operation_date &&
  form.title.trim(),
))

applyScopeFilters(props.scopeFilters)

onMounted(() => {
  void loadRecords()
})

watch(
  () => props.scopeFilters,
  (scope) => {
    applyScopeFilters(scope)
    void loadRecords()
  },
  { deep: true },
)

async function loadRecords() {
  loading.value = true
  errorMessage.value = ''
  try {
    records.value = await listFarmOperations(cleanQuery(filters))
    if (detailRecord.value && !records.value.items.some((item) => item.operation_id === detailRecord.value?.operation_id)) {
      detailRecord.value = null
    }
  } catch (err) {
    errorMessage.value = apiErrorText(err, '农事记录读取失败')
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  filters.farm_id = props.scopeFilters.farm_id ?? ''
  filters.field_id = props.scopeFilters.field_id ?? ''
  filters.season_id = props.scopeFilters.season_id ?? ''
  filters.operation_type = ''
  filters.date_from = ''
  filters.date_to = ''
  filters.offset = 0
  void loadRecords()
}

function applyScopeFilters(scope: ConsoleScopeFilters = {}) {
  filters.farm_id = scope.farm_id ?? ''
  filters.field_id = scope.field_id ?? ''
  filters.season_id = scope.season_id ?? ''
  filters.offset = 0
}

function startCreate() {
  Object.assign(form, emptyForm())
  editingRecord.value = null
  formError.value = ''
  formVisible.value = true
  if (filters.farm_id) form.farm_id = filters.farm_id
  if (filters.field_id) form.field_id = filters.field_id
  if (filters.season_id) form.season_id = filters.season_id
}

function startEdit(record: FarmOperationRecord) {
  Object.assign(form, formFromRecord(record))
  editingRecord.value = record
  formError.value = ''
  formVisible.value = true
}

function closeForm() {
  formVisible.value = false
  formError.value = ''
  editingRecord.value = null
}

async function submitForm() {
  if (!canSubmit.value) return
  saving.value = true
  formError.value = ''
  try {
    if (editingRecord.value) {
      const updated = await updateFarmOperation(editingRecord.value.operation_id, updatePayloadFromForm(form))
      replaceRecord(updated)
      detailRecord.value = updated
    } else {
      const created = await createFarmOperation(createPayloadFromForm(form))
      records.value = {
        ...records.value,
        items: [created, ...records.value.items],
        total: records.value.total + 1,
      }
      detailRecord.value = created
    }
    closeForm()
  } catch (err) {
    formError.value = apiErrorText(err, '农事记录保存失败')
  } finally {
    saving.value = false
  }
}

async function archiveRecord(record: FarmOperationRecord) {
  const confirmed = window.confirm(`确认归档“${record.title}”？归档后默认列表不再显示。`)
  if (!confirmed) return
  errorMessage.value = ''
  try {
    await deleteFarmOperation(record.operation_id)
    records.value = {
      ...records.value,
      items: records.value.items.filter((item) => item.operation_id !== record.operation_id),
      total: Math.max(0, records.value.total - 1),
    }
    if (detailRecord.value?.operation_id === record.operation_id) detailRecord.value = null
  } catch (err) {
    errorMessage.value = apiErrorText(err, '农事记录归档失败')
  }
}

function toggleDetail(record: FarmOperationRecord) {
  detailRecord.value = detailRecord.value?.operation_id === record.operation_id ? null : record
}

function replaceRecord(updated: FarmOperationRecord) {
  records.value = {
    ...records.value,
    items: records.value.items.map((item) => item.operation_id === updated.operation_id ? updated : item),
  }
}

function cleanQuery(query: FarmOperationRecordQuery): FarmOperationRecordQuery {
  return {
    farm_id: trimOptional(query.farm_id),
    field_id: trimOptional(query.field_id),
    season_id: trimOptional(query.season_id),
    operation_type: trimOptional(query.operation_type),
    date_from: trimOptional(query.date_from),
    date_to: trimOptional(query.date_to),
    limit: query.limit ?? 50,
    offset: query.offset ?? 0,
  }
}

function emptyForm(): OperationFormState {
  return {
    farm_id: '',
    field_id: '',
    season_id: '',
    crop_stage: '',
    operation_type: '',
    operation_date: new Date().toISOString().slice(0, 10),
    title: '',
    description: '',
    operation_method: '',
    materials_used: '',
    target_problem: '',
    observed_condition: '',
    weather_condition: '',
    area_affected_mu: '',
    operator_name: '',
    attachments_summary: '',
    source_type: 'manual',
    related_algorithm_task_id: '',
    related_result_id: '',
    related_source_id: '',
  }
}

function formFromRecord(record: FarmOperationRecord): OperationFormState {
  return {
    farm_id: record.farm_id,
    field_id: record.field_id,
    season_id: record.season_id || '',
    crop_stage: record.crop_stage || '',
    operation_type: record.operation_type,
    operation_date: record.operation_date,
    title: record.title,
    description: record.description || '',
    operation_method: record.operation_method || '',
    materials_used: record.materials_used || '',
    target_problem: record.target_problem || '',
    observed_condition: record.observed_condition || '',
    weather_condition: record.weather_condition || '',
    area_affected_mu: record.area_affected_mu === null || record.area_affected_mu === undefined ? '' : String(record.area_affected_mu),
    operator_name: record.operator_name || '',
    attachments_summary: record.attachments_summary || '',
    source_type: sourceTypeValue(record.source_type),
    related_algorithm_task_id: record.related_algorithm_task_id || '',
    related_result_id: record.related_result_id || '',
    related_source_id: record.related_source_id || '',
  }
}

function createPayloadFromForm(state: OperationFormState): FarmOperationRecordCreate {
  return {
    farm_id: state.farm_id.trim(),
    field_id: state.field_id.trim(),
    season_id: nullable(state.season_id),
    crop: 'rice',
    crop_stage: nullable(state.crop_stage),
    operation_type: state.operation_type.trim(),
    operation_date: state.operation_date,
    title: state.title.trim(),
    description: nullable(state.description),
    operation_method: nullable(state.operation_method),
    materials_used: nullable(state.materials_used),
    target_problem: nullable(state.target_problem),
    observed_condition: nullable(state.observed_condition),
    weather_condition: nullable(state.weather_condition),
    area_affected_mu: numberOrNull(state.area_affected_mu),
    operator_name: nullable(state.operator_name),
    attachments_summary: nullable(state.attachments_summary),
    source_type: state.source_type,
    related_algorithm_task_id: nullable(state.related_algorithm_task_id),
    related_result_id: nullable(state.related_result_id),
    related_source_id: nullable(state.related_source_id),
  }
}

function updatePayloadFromForm(state: OperationFormState): FarmOperationRecordUpdate {
  const payload = createPayloadFromForm(state)
  const { farm_id: _farmId, field_id: _fieldId, ...updates } = payload
  return updates
}

function nullable(value: string): string | null {
  const trimmed = value.trim()
  return trimmed ? trimmed : null
}

function trimOptional(value: string | number | undefined): string | undefined {
  if (value === undefined) return undefined
  const trimmed = String(value).trim()
  return trimmed ? trimmed : undefined
}

function numberOrNull(value: string): number | null {
  if (!value.trim()) return null
  const parsed = Number(value)
  return Number.isFinite(parsed) ? parsed : null
}

function sourceTypeValue(value: string): OperationFormState['source_type'] {
  if (value === 'imported' || value === 'algorithm_suggested' || value === 'expert_reviewed') return value
  return 'manual'
}

function sourceLabel(value: string) {
  const labels: Record<string, string> = {
    manual: '人工记录',
    imported: '导入资料',
    algorithm_suggested: '参考算法建议',
    expert_reviewed: '专家复核',
  }
  return labels[value] || value
}

function reviewLabel(value: string) {
  const labels: Record<string, string> = {
    pending: '待确认',
    manual: '人工记录',
    reviewed: '已复核',
    rejected: '已退回',
  }
  return labels[value] || value || '待确认'
}

function formatDate(value: string) {
  return value || '未登记'
}

function formatArea(value?: number | null) {
  if (value === null || value === undefined) return '未登记'
  return `${Number(value).toFixed(2).replace(/\.?0+$/, '')} 亩`
}

function apiErrorText(err: unknown, fallback: string) {
  if (err instanceof ApiRequestError) {
    if (err.status === 403) return '当前账号无权查看该范围内的农事记录。'
    if (err.status === 404) return '记录、农场或田块不存在，或当前账号不可见。'
    if (err.status === 400 || err.status === 422) return `请检查必填信息和授权范围：${err.detail}`
    return `${fallback}：${err.detail}`
  }
  return fallback
}
</script>

<style scoped>
.operation-page {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.section-head,
.filter-panel,
.form-panel,
.list-panel,
.boundary-note {
  border: 1px solid var(--border-strong);
  border-radius: 16px;
  background: var(--section-bg);
  padding: 16px;
}

.section-head,
.card-head,
.form-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
}

.section-head span,
.form-head span,
.detail-panel span {
  color: var(--primary);
  font-size: 11px;
  font-weight: 900;
}

.section-head h2,
.form-head h3,
.card-head h3,
.detail-panel h4 {
  color: var(--text-main);
  margin: 3px 0 4px;
}

.section-head p,
.card-head p,
.detail-panel p {
  color: var(--text-muted);
  font-size: 13px;
  line-height: 1.6;
  margin: 0;
}

.boundary-note {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  background: #fff7ed;
  border-color: rgba(251, 146, 60, 0.28);
  color: #8a4b18;
  font-size: 13px;
  line-height: 1.7;
}

.boundary-note strong {
  flex: 0 0 auto;
  color: #9a3412;
}

.filter-panel,
.form-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}

label {
  display: flex;
  flex-direction: column;
  gap: 6px;
  color: var(--text-sub);
  font-size: 12px;
  font-weight: 800;
}

label.wide {
  grid-column: span 2;
}

input,
select,
textarea {
  border: 1px solid var(--border);
  border-radius: 10px;
  background: var(--card-bg);
  color: var(--text-main);
  font-size: 13px;
  padding: 9px 10px;
  outline: none;
}

textarea {
  resize: vertical;
  line-height: 1.5;
}

input:disabled {
  color: var(--text-muted);
  background: var(--muted-panel-bg);
}

.filter-actions,
.form-actions {
  display: flex;
  align-items: flex-end;
  gap: 8px;
}

.primary-btn,
.ghost-btn,
.icon-btn,
.card-head button,
.action-cell button {
  border-radius: 10px;
  font-size: 12px;
  font-weight: 900;
  padding: 8px 11px;
}

.primary-btn {
  border: 1px solid var(--primary);
  background: var(--primary);
  color: #ffffff;
}

.primary-btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
}

.ghost-btn,
.card-head button,
.action-cell button,
.icon-btn {
  border: 1px solid var(--border);
  background: var(--card-bg);
  color: var(--primary);
}

.danger-btn {
  color: var(--danger) !important;
}

.form-panel,
.list-panel {
  background: var(--card-bg);
  box-shadow: var(--shadow-card-soft);
}

.fertilizer-note,
.result-note,
.error-panel {
  margin-top: 12px;
  border-radius: 12px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.6;
}

.fertilizer-note {
  border: 1px solid rgba(245, 158, 11, 0.3);
  background: #fffbeb;
  color: #92400e;
}

.result-note {
  border: 1px solid rgba(59, 130, 246, 0.22);
  background: #eff6ff;
  color: #1d4ed8;
}

.error-panel {
  border: 1px solid rgba(220, 38, 38, 0.25);
  background: #fef2f2;
  color: var(--danger);
}

.form-actions {
  margin-top: 14px;
}

.table-wrap {
  border: 1px solid var(--border);
  border-radius: 12px;
  overflow: auto;
  margin-top: 12px;
}

table {
  width: 100%;
  min-width: 1100px;
  border-collapse: collapse;
}

th,
td {
  border-bottom: 1px solid var(--border);
  padding: 10px 12px;
  text-align: left;
  white-space: nowrap;
  font-size: 12px;
}

th {
  background: var(--table-head-bg);
  color: var(--text-sub);
  font-weight: 900;
}

.primary-cell strong,
.secondary-cell strong {
  display: block;
  color: var(--text-main);
  font-size: 13px;
  margin-bottom: 4px;
}

.primary-cell span,
.secondary-cell span {
  display: block;
  color: var(--text-muted);
  font-size: 11px;
  max-width: 260px;
  overflow: hidden;
  text-overflow: ellipsis;
}

.status-pill {
  display: inline-flex;
  border-radius: 9px;
  padding: 5px 7px;
  font-size: 11px;
  font-weight: 900;
}

.status-pill.info {
  color: #1d4ed8;
  background: #eff6ff;
}

.status-pill.warning {
  color: #92400e;
  background: #fffbeb;
}

.action-cell {
  display: flex;
  gap: 6px;
}

.empty-panel {
  border: 1px dashed var(--border-strong);
  border-radius: 12px;
  background: var(--muted-panel-bg);
  color: var(--text-muted);
  font-size: 13px;
  padding: 16px;
  text-align: center;
  margin-top: 12px;
}

.detail-panel {
  margin-top: 12px;
  border: 1px solid var(--border);
  border-radius: 14px;
  background: var(--muted-panel-bg);
  padding: 14px;
}

.detail-panel dl {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
  margin: 12px 0 0;
}

.detail-panel div {
  min-width: 0;
}

.detail-panel dt {
  color: var(--text-muted);
  font-size: 11px;
  font-weight: 900;
}

.detail-panel dd {
  color: var(--text-main);
  font-size: 12px;
  margin: 4px 0 0;
  overflow-wrap: anywhere;
}

@media (max-width: 900px) {
  .section-head,
  .card-head,
  .form-head,
  .boundary-note {
    flex-direction: column;
  }

  .filter-panel,
  .form-grid,
  .detail-panel dl {
    grid-template-columns: 1fr;
  }

  label.wide {
    grid-column: span 1;
  }
}
</style>
