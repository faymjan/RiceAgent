<template>
  <section class="fertilizer-page">
    <div class="section-head">
      <div>
        <span>Fertilizer Application Records</span>
        <h2>施肥记录</h2>
        <p>记录实际发生的施肥执行行为，包括基肥、分蘖肥、穗肥、叶面肥、有机肥和其他追肥操作。</p>
      </div>
      <button type="button" class="primary-btn" @click="startCreate">新增施肥记录</button>
    </div>

    <div class="boundary-note">
      <strong>边界说明</strong>
      <span>施肥记录是实际执行记录，不是算法处方或处方图。关联算法结果只表示参考或关联，不代表算法自动施肥；未允许数值引用的分析结果不能作为正式执行处方，实际用量必须由人工记录、导入或可信采集流程填写。</span>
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
        <span>生育阶段</span>
        <input v-model="filters.crop_stage" placeholder="例如 分蘖期" />
      </label>
      <label>
        <span>施肥阶段</span>
        <select v-model="filters.fertilizer_stage">
          <option value="">全部阶段</option>
          <option v-for="stage in fertilizerStages" :key="stage.value" :value="stage.value">{{ stage.label }}</option>
        </select>
      </label>
      <label>
        <span>审核状态</span>
        <select v-model="filters.review_status">
          <option value="">全部状态</option>
          <option value="draft">草稿</option>
          <option value="submitted">已提交</option>
          <option value="reviewed">已复核</option>
          <option value="rejected">已退回</option>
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
          <h3>{{ editingRecord ? '编辑施肥记录' : '新增施肥记录' }}</h3>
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
          <span>作物</span>
          <input v-model="form.crop" placeholder="例如 水稻" />
        </label>
        <label>
          <span>生育阶段</span>
          <input v-model="form.crop_stage" placeholder="例如 分蘖期、拔节期" />
        </label>
        <label>
          <span>施肥日期 *</span>
          <input v-model="form.application_date" type="date" />
        </label>
        <label>
          <span>施肥阶段 *</span>
          <select v-model="form.fertilizer_stage">
            <option value="">请选择施肥阶段</option>
            <option v-for="stage in fertilizerStages" :key="stage.value" :value="stage.value">{{ stage.label }}</option>
          </select>
        </label>
        <label>
          <span>肥料名称 *</span>
          <input v-model="form.fertilizer_name" placeholder="例如 尿素、复合肥、有机肥" />
        </label>
        <label>
          <span>肥料类型</span>
          <select v-model="form.fertilizer_type">
            <option value="">未选择</option>
            <option v-for="type in fertilizerTypes" :key="type.value" :value="type.value">{{ type.label }}</option>
          </select>
        </label>
        <label>
          <span>养分类型</span>
          <select v-model="form.nutrient_type">
            <option value="">未选择</option>
            <option value="N">氮 N</option>
            <option value="P2O5">磷 P2O5</option>
            <option value="K2O">钾 K2O</option>
            <option value="NPK">氮磷钾 NPK</option>
            <option value="organic">有机质</option>
            <option value="trace">微量元素</option>
            <option value="mixed">混合</option>
            <option value="unknown">未知</option>
          </select>
        </label>
        <label>
          <span>施肥方式</span>
          <select v-model="form.application_method">
            <option value="">未选择</option>
            <option v-for="method in applicationMethods" :key="method.value" :value="method.value">{{ method.label }}</option>
          </select>
        </label>
        <label>
          <span>实际用量</span>
          <input v-model="form.amount_value" type="number" min="0" step="0.01" placeholder="人工记录的施肥用量" />
        </label>
        <label>
          <span>用量单位</span>
          <input v-model="form.amount_unit" placeholder="例如 kg/亩、kg/ha、L/亩" />
        </label>
        <label>
          <span>施用面积</span>
          <input v-model="form.area_applied_mu" type="number" min="0" step="0.01" placeholder="亩" />
        </label>
        <label>
          <span>总用量</span>
          <input v-model="form.total_amount" type="number" min="0" step="0.01" placeholder="可选总量" />
        </label>
        <label>
          <span>操作人</span>
          <input v-model="form.operator_name" placeholder="记录人或施肥人" />
        </label>
        <label>
          <span>天气情况</span>
          <input v-model="form.weather_condition" placeholder="例如 晴、阴、小雨" />
        </label>
        <label>
          <span>是否参考建议</span>
          <select v-model="form.followed_recommendation">
            <option value="unknown">未说明</option>
            <option value="yes">完全参考</option>
            <option value="partial">部分参考</option>
            <option value="no">未参考</option>
          </select>
        </label>
        <label>
          <span>来源类型</span>
          <select v-model="form.source_type">
            <option value="manual">人工记录</option>
            <option value="imported">导入资料</option>
            <option value="algorithm_referenced">参考算法结果</option>
            <option value="expert_reviewed">专家复核</option>
          </select>
        </label>
        <label>
          <span>可信等级</span>
          <select v-model="form.confidence_level">
            <option value="low">低</option>
            <option value="medium">中</option>
            <option value="high">高</option>
          </select>
        </label>
        <label>
          <span>审核状态</span>
          <select v-model="form.review_status">
            <option value="draft">草稿</option>
            <option value="submitted">已提交</option>
            <option value="reviewed">已复核</option>
            <option value="rejected">已退回</option>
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
          <span>关联农事记录</span>
          <input v-model="form.related_operation_id" placeholder="可选农事记录编号" />
        </label>
        <label class="wide">
          <span>标题</span>
          <input v-model="form.title" placeholder="例如 分蘖期追施尿素" />
        </label>
        <label class="wide">
          <span>田间情况</span>
          <textarea v-model="form.field_condition" rows="3" placeholder="记录施肥前后田间水层、苗情、土壤或作业条件"></textarea>
        </label>
        <label class="wide">
          <span>差异原因</span>
          <textarea v-model="form.deviation_reason" rows="2" placeholder="如与建议不同，说明现场调整原因"></textarea>
        </label>
        <label class="wide">
          <span>详细说明</span>
          <textarea v-model="form.description" rows="3" placeholder="补充说明本次实际施肥过程"></textarea>
        </label>
        <label class="wide">
          <span>备注</span>
          <textarea v-model="form.notes" rows="2" placeholder="其他备注"></textarea>
        </label>
      </div>

      <div class="amount-note">
        实际用量是本次作业记录值。页面不会根据参考的算法结果、算法任务或结果文件自动填入或推算用量；未允许数值引用的结果不能作为正式施肥处方。
      </div>
      <div v-if="form.related_result_id" class="result-note">
        关联算法结果只表示曾参考该结果；即使存在分析结果编号，也不代表算法已经执行施肥。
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
          <h3>施肥记录列表</h3>
          <p>共 {{ records.total }} 条记录。列表展示施肥日期、农场、田块、种植季、肥料类型、施肥方式、施肥用量和是否参考分析结果。</p>
        </div>
        <button type="button" @click="loadRecords">刷新</button>
      </div>

      <div v-if="loading" class="empty-panel">正在读取施肥记录…</div>
      <div v-else-if="errorMessage" class="empty-panel error-panel">{{ errorMessage }}</div>
      <div v-else-if="records.items.length === 0" class="empty-panel">暂无施肥记录，可新增一条实际发生的施肥执行记录。</div>
      <div v-else class="table-wrap">
        <table>
          <thead>
            <tr>
              <th>日期</th>
              <th>农场</th>
              <th>田块</th>
              <th>种植季</th>
              <th>生育阶段</th>
              <th>施肥阶段</th>
              <th>肥料</th>
              <th>养分</th>
              <th>实际用量</th>
              <th>施肥方式</th>
              <th>参考分析</th>
              <th>状态</th>
              <th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="record in records.items" :key="record.fertilizer_record_id">
              <td>{{ formatDate(record.application_date) }}</td>
              <td>{{ displayFarmLabel(record) }}</td>
              <td class="secondary-cell">
                <strong>{{ displayFieldLabel(record) }}</strong>
              </td>
              <td>{{ displaySeasonLabel(record) }}</td>
              <td>{{ record.crop_stage || '未登记' }}</td>
              <td>
                <span class="status-pill info">{{ fertilizerStageLabel(record.fertilizer_stage) }}</span>
              </td>
              <td class="primary-cell">
                <strong>{{ record.fertilizer_name }}</strong>
                <span>{{ fertilizerTypeLabel(record.fertilizer_type) }}</span>
              </td>
              <td>{{ record.nutrient_type || '未登记' }}</td>
              <td>{{ formatAmount(record) }}</td>
              <td>{{ applicationMethodLabel(record.application_method) }}</td>
              <td>
                {{ displayTrustedResultLabel(record.related_result_id) }}
                <small>{{ followedLabel(record.followed_recommendation) }}</small>
              </td>
              <td>{{ reviewLabel(record.review_status) }}</td>
              <td class="action-cell">
                <button type="button" @click="toggleDetail(record)">{{ detailRecord?.fertilizer_record_id === record.fertilizer_record_id ? '收起' : '详情' }}</button>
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
          <h4>{{ detailRecord.title || `${fertilizerStageLabel(detailRecord.fertilizer_stage)} · ${detailRecord.fertilizer_name}` }}</h4>
          <p>{{ detailRecord.description || '暂无详细说明。' }}</p>
        </div>
        <dl>
          <div><dt>作物</dt><dd>{{ detailRecord.crop || '未登记' }}</dd></div>
          <div><dt>施用面积</dt><dd>{{ formatArea(detailRecord.area_applied_mu) }}</dd></div>
          <div><dt>总用量</dt><dd>{{ formatNumber(detailRecord.total_amount) }}</dd></div>
          <div><dt>操作人</dt><dd>{{ detailRecord.operator_name || detailRecord.created_by }}</dd></div>
          <div><dt>天气情况</dt><dd>{{ detailRecord.weather_condition || '未登记' }}</dd></div>
          <div><dt>田间情况</dt><dd>{{ detailRecord.field_condition || '未登记' }}</dd></div>
          <div><dt>来源类型</dt><dd>{{ sourceLabel(detailRecord.source_type) }}</dd></div>
          <div><dt>可信等级</dt><dd>{{ confidenceLabel(detailRecord.confidence_level) }}</dd></div>
          <div><dt>关联算法任务</dt><dd>{{ detailRecord.related_algorithm_task_id ? '已关联算法任务' : '未关联' }}</dd></div>
          <div><dt>参考的分析结果</dt><dd>{{ displayTrustedResultLabel(detailRecord.related_result_id) }}</dd></div>
          <div><dt>关联农事记录</dt><dd>{{ detailRecord.related_operation_id || '未关联' }}</dd></div>
          <div><dt>差异原因</dt><dd>{{ detailRecord.deviation_reason || '未登记' }}</dd></div>
          <div><dt>备注</dt><dd>{{ detailRecord.notes || '未登记' }}</dd></div>
        </dl>
        <div v-if="detailRecord.related_result_id" class="result-note detail-note">
        该分析结果只是参考或关联，不表示算法自动施肥；本记录中的用量仍是实际记录值。
        </div>
        <details class="trace-panel">
          <summary>追溯信息</summary>
          <dl>
            <div><dt>施肥记录追踪编号</dt><dd>{{ displayTraceValue(detailRecord.fertilizer_record_id) }}</dd></div>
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
  createFertilizerRecord,
  deleteFertilizerRecord,
  listFertilizerRecords,
  updateFertilizerRecord,
} from '@/api/fertilizerRecords'
import { ApiRequestError } from '@/api/client'
import {
  displayFarmLabel,
  displayFieldLabel,
  displaySeasonLabel,
  displayTraceValue,
  displayTrustedResultLabel,
} from '@/utils/displayLabels'
import type {
  FertilizerRecord,
  FertilizerRecordCreate,
  FertilizerRecordListResponse,
  FertilizerRecordQuery,
  FertilizerRecordUpdate,
  FertilizerSourceType,
  FollowedRecommendation,
} from '@/types/fertilizerRecord'
import type { ConsoleScopeFilters } from '@/types/consoleScope'

interface FertilizerFormState {
  farm_id: string
  field_id: string
  season_id: string
  crop: string
  crop_stage: string
  application_date: string
  fertilizer_stage: string
  title: string
  description: string
  fertilizer_name: string
  fertilizer_type: string
  nutrient_type: string
  application_method: string
  amount_value: string
  amount_unit: string
  area_applied_mu: string
  total_amount: string
  operator_name: string
  weather_condition: string
  field_condition: string
  notes: string
  related_algorithm_task_id: string
  related_result_id: string
  related_operation_id: string
  followed_recommendation: FollowedRecommendation
  deviation_reason: string
  source_type: FertilizerSourceType
  confidence_level: string
  review_status: string
}

const fertilizerStages = [
  { value: 'base_fertilizer', label: '基肥' },
  { value: 'tillering_fertilizer', label: '分蘖肥' },
  { value: 'panicle_fertilizer', label: '穗肥' },
  { value: 'grain_filling_fertilizer', label: '灌浆肥' },
  { value: 'topdressing', label: '追肥' },
  { value: 'foliar_fertilizer', label: '叶面肥' },
  { value: 'organic_fertilizer', label: '有机肥' },
  { value: 'compound_fertilizer', label: '复合肥' },
  { value: 'potassium_fertilizer', label: '钾肥' },
  { value: 'phosphorus_fertilizer', label: '磷肥' },
  { value: 'nitrogen_fertilizer', label: '氮肥' },
  { value: 'other', label: '其他施肥' },
]
const fertilizerTypes = [
  { value: 'urea', label: '尿素' },
  { value: 'compound_fertilizer', label: '复合肥' },
  { value: 'organic_fertilizer', label: '有机肥' },
  { value: 'potassium_fertilizer', label: '钾肥' },
  { value: 'phosphorus_fertilizer', label: '磷肥' },
  { value: 'nitrogen_fertilizer', label: '氮肥' },
  { value: 'foliar_fertilizer', label: '叶面肥' },
  { value: 'other', label: '其他' },
]
const applicationMethods = [
  { value: 'broadcast', label: '撒施' },
  { value: 'band_placement', label: '条施' },
  { value: 'hole_application', label: '穴施' },
  { value: 'mechanical_application', label: '机械施肥' },
  { value: 'drone', label: '无人机作业' },
  { value: 'foliar_spray', label: '叶面喷施' },
  { value: 'other', label: '其他' },
]

const props = withDefaults(defineProps<{
  scopeFilters?: ConsoleScopeFilters
}>(), {
  scopeFilters: () => ({}),
})

const filters = reactive<FertilizerRecordQuery>({
  farm_id: '',
  field_id: '',
  season_id: '',
  crop_stage: '',
  fertilizer_stage: '',
  review_status: '',
  date_from: '',
  date_to: '',
  limit: 50,
  offset: 0,
})
const records = ref<FertilizerRecordListResponse>({ items: [], total: 0, limit: 50, offset: 0 })
const loading = ref(false)
const saving = ref(false)
const errorMessage = ref('')
const formError = ref('')
const formVisible = ref(false)
const editingRecord = ref<FertilizerRecord | null>(null)
const detailRecord = ref<FertilizerRecord | null>(null)

const form = reactive<FertilizerFormState>(emptyForm())
const canSubmit = computed(() => Boolean(
  form.farm_id.trim() &&
  form.field_id.trim() &&
  form.application_date &&
  form.fertilizer_stage.trim() &&
  form.fertilizer_name.trim(),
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
    records.value = await listFertilizerRecords(cleanQuery(filters))
    if (detailRecord.value && !records.value.items.some((item) => item.fertilizer_record_id === detailRecord.value?.fertilizer_record_id)) {
      detailRecord.value = null
    }
  } catch (err) {
    errorMessage.value = apiErrorText(err, '施肥记录读取失败')
  } finally {
    loading.value = false
  }
}

function resetFilters() {
  filters.farm_id = props.scopeFilters.farm_id ?? ''
  filters.field_id = props.scopeFilters.field_id ?? ''
  filters.season_id = props.scopeFilters.season_id ?? ''
  filters.crop_stage = ''
  filters.fertilizer_stage = ''
  filters.review_status = ''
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
  if (filters.crop_stage) form.crop_stage = filters.crop_stage
  if (filters.fertilizer_stage) form.fertilizer_stage = filters.fertilizer_stage
}

function startEdit(record: FertilizerRecord) {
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
      const updated = await updateFertilizerRecord(
        editingRecord.value.fertilizer_record_id,
        updatePayloadFromForm(form),
      )
      replaceRecord(updated)
      detailRecord.value = updated
    } else {
      const created = await createFertilizerRecord(createPayloadFromForm(form))
      records.value = {
        ...records.value,
        items: [created, ...records.value.items],
        total: records.value.total + 1,
      }
      detailRecord.value = created
    }
    closeForm()
  } catch (err) {
    formError.value = apiErrorText(err, '施肥记录保存失败')
  } finally {
    saving.value = false
  }
}

async function archiveRecord(record: FertilizerRecord) {
  const confirmed = window.confirm(`确认归档“${record.title || record.fertilizer_name}”？归档后默认列表不再显示。`)
  if (!confirmed) return
  errorMessage.value = ''
  try {
    await deleteFertilizerRecord(record.fertilizer_record_id)
    records.value = {
      ...records.value,
      items: records.value.items.filter((item) => item.fertilizer_record_id !== record.fertilizer_record_id),
      total: Math.max(0, records.value.total - 1),
    }
    if (detailRecord.value?.fertilizer_record_id === record.fertilizer_record_id) detailRecord.value = null
  } catch (err) {
    errorMessage.value = apiErrorText(err, '施肥记录归档失败')
  }
}

function toggleDetail(record: FertilizerRecord) {
  detailRecord.value = detailRecord.value?.fertilizer_record_id === record.fertilizer_record_id ? null : record
}

function replaceRecord(updated: FertilizerRecord) {
  records.value = {
    ...records.value,
    items: records.value.items.map((item) => item.fertilizer_record_id === updated.fertilizer_record_id ? updated : item),
  }
}

function cleanQuery(query: FertilizerRecordQuery): FertilizerRecordQuery {
  return {
    farm_id: trimOptional(query.farm_id),
    field_id: trimOptional(query.field_id),
    season_id: trimOptional(query.season_id),
    crop_stage: trimOptional(query.crop_stage),
    fertilizer_stage: trimOptional(query.fertilizer_stage),
    review_status: trimOptional(query.review_status),
    date_from: trimOptional(query.date_from),
    date_to: trimOptional(query.date_to),
    limit: query.limit ?? 50,
    offset: query.offset ?? 0,
  }
}

function emptyForm(): FertilizerFormState {
  return {
    farm_id: '',
    field_id: '',
    season_id: '',
    crop: 'rice',
    crop_stage: '',
    application_date: new Date().toISOString().slice(0, 10),
    fertilizer_stage: '',
    title: '',
    description: '',
    fertilizer_name: '',
    fertilizer_type: '',
    nutrient_type: '',
    application_method: '',
    amount_value: '',
    amount_unit: '',
    area_applied_mu: '',
    total_amount: '',
    operator_name: '',
    weather_condition: '',
    field_condition: '',
    notes: '',
    related_algorithm_task_id: '',
    related_result_id: '',
    related_operation_id: '',
    followed_recommendation: 'unknown',
    deviation_reason: '',
    source_type: 'manual',
    confidence_level: 'medium',
    review_status: 'draft',
  }
}

function formFromRecord(record: FertilizerRecord): FertilizerFormState {
  return {
    farm_id: record.farm_id,
    field_id: record.field_id,
    season_id: record.season_id || '',
    crop: record.crop || 'rice',
    crop_stage: record.crop_stage || '',
    application_date: record.application_date,
    fertilizer_stage: record.fertilizer_stage,
    title: record.title || '',
    description: record.description || '',
    fertilizer_name: record.fertilizer_name,
    fertilizer_type: record.fertilizer_type || '',
    nutrient_type: record.nutrient_type || '',
    application_method: record.application_method || '',
    amount_value: valueToString(record.amount_value),
    amount_unit: record.amount_unit || '',
    area_applied_mu: valueToString(record.area_applied_mu),
    total_amount: valueToString(record.total_amount),
    operator_name: record.operator_name || '',
    weather_condition: record.weather_condition || '',
    field_condition: record.field_condition || '',
    notes: record.notes || '',
    related_algorithm_task_id: record.related_algorithm_task_id || '',
    related_result_id: record.related_result_id || '',
    related_operation_id: record.related_operation_id || '',
    followed_recommendation: followedValue(record.followed_recommendation),
    deviation_reason: record.deviation_reason || '',
    source_type: sourceTypeValue(record.source_type),
    confidence_level: record.confidence_level || 'medium',
    review_status: record.review_status || 'draft',
  }
}

function createPayloadFromForm(state: FertilizerFormState): FertilizerRecordCreate {
  return {
    farm_id: state.farm_id.trim(),
    field_id: state.field_id.trim(),
    season_id: nullable(state.season_id),
    crop: state.crop.trim() || 'rice',
    crop_stage: nullable(state.crop_stage),
    application_date: state.application_date,
    fertilizer_stage: state.fertilizer_stage.trim(),
    title: nullable(state.title),
    description: nullable(state.description),
    fertilizer_name: state.fertilizer_name.trim(),
    fertilizer_type: nullable(state.fertilizer_type),
    nutrient_type: nullable(state.nutrient_type),
    application_method: nullable(state.application_method),
    amount_value: numberOrNull(state.amount_value),
    amount_unit: nullable(state.amount_unit),
    area_applied_mu: numberOrNull(state.area_applied_mu),
    total_amount: numberOrNull(state.total_amount),
    operator_name: nullable(state.operator_name),
    weather_condition: nullable(state.weather_condition),
    field_condition: nullable(state.field_condition),
    notes: nullable(state.notes),
    related_algorithm_task_id: nullable(state.related_algorithm_task_id),
    related_result_id: nullable(state.related_result_id),
    related_operation_id: nullable(state.related_operation_id),
    followed_recommendation: state.followed_recommendation,
    deviation_reason: nullable(state.deviation_reason),
    source_type: state.source_type,
    confidence_level: state.confidence_level,
    review_status: state.review_status,
  }
}

function updatePayloadFromForm(state: FertilizerFormState): FertilizerRecordUpdate {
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

function valueToString(value?: number | null): string {
  return value === null || value === undefined ? '' : String(value)
}

function followedValue(value: string): FollowedRecommendation {
  if (value === 'yes' || value === 'partial' || value === 'no') return value
  return 'unknown'
}

function sourceTypeValue(value: string): FertilizerSourceType {
  if (value === 'imported' || value === 'algorithm_referenced' || value === 'expert_reviewed') return value
  return 'manual'
}

function sourceLabel(value: string) {
  const labels: Record<string, string> = {
    manual: '人工记录',
    imported: '导入资料',
    algorithm_referenced: '参考算法结果',
    expert_reviewed: '专家复核',
  }
  return labels[value] || value
}

function followedLabel(value: string) {
  const labels: Record<string, string> = {
    yes: '完全参考',
    partial: '部分参考',
    no: '未参考',
    unknown: '未说明',
  }
  return labels[value] || value || '未说明'
}

function reviewLabel(value: string) {
  const labels: Record<string, string> = {
    draft: '草稿',
    submitted: '已提交',
    reviewed: '已复核',
    rejected: '已退回',
    pending: '待确认',
  }
  return labels[value] || value || '草稿'
}

function confidenceLabel(value: string) {
  const labels: Record<string, string> = {
    low: '低',
    medium: '中',
    high: '高',
    unreviewed: '未复核',
  }
  return labels[value] || value || '中'
}

function fertilizerStageLabel(value?: string | null) {
  return fertilizerStages.find((item) => item.value === value)?.label || value || '未登记'
}

function fertilizerTypeLabel(value?: string | null) {
  return fertilizerTypes.find((item) => item.value === value)?.label || value || '未登记'
}

function applicationMethodLabel(value?: string | null) {
  return applicationMethods.find((item) => item.value === value)?.label || value || '未登记'
}

function formatDate(value: string) {
  return value || '未登记'
}

function formatNumber(value?: number | null) {
  if (value === null || value === undefined) return '未登记'
  return Number(value).toFixed(2).replace(/\.?0+$/, '')
}

function formatArea(value?: number | null) {
  if (value === null || value === undefined) return '未登记'
  return `${formatNumber(value)} 亩`
}

function formatAmount(record: FertilizerRecord) {
  if (record.amount_value === null || record.amount_value === undefined) return '未登记'
  return `${formatNumber(record.amount_value)} ${record.amount_unit || ''}`.trim()
}

function apiErrorText(err: unknown, fallback: string) {
  if (err instanceof ApiRequestError) {
    if (err.status === 403) return '当前账号无权查看或维护该范围内的施肥记录。'
    if (err.status === 404) return '记录、农场或田块不存在，或当前账号不可见。'
    if (err.status === 400 || err.status === 422) return `请检查必填信息、数值格式和授权范围：${err.detail}`
    if (err.status === 0) return '无法连接后端服务，请确认后端已启动。'
    return `${fallback}：${err.detail}`
  }
  return fallback
}
</script>

<style scoped>
.fertilizer-page {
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

.amount-note,
.result-note,
.error-panel {
  margin-top: 12px;
  border-radius: 12px;
  padding: 10px 12px;
  font-size: 13px;
  line-height: 1.6;
}

.amount-note {
  border: 1px solid rgba(245, 158, 11, 0.3);
  background: #fffbeb;
  color: #92400e;
}

.result-note {
  border: 1px solid rgba(59, 130, 246, 0.22);
  background: #eff6ff;
  color: #1d4ed8;
}

.detail-note {
  margin-top: 14px;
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
  min-width: 1280px;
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
