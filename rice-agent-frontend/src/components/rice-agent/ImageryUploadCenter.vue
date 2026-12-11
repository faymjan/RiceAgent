<template>
  <section class="asset-upload-center" aria-labelledby="imagery-upload-title">
    <header class="section-head">
      <div><span>影像资产登记</span><h2 id="imagery-upload-title">上传 RGB 影像</h2><p>登记真实影像与范围信息，不触发算法计算。</p></div>
      <AppButton size="small" variant="ghost" :loading="lookupLoading" @click="refreshLookups">刷新范围</AppButton>
    </header>

    <AppAlert tone="info" title="上传不等于分析就绪">文件登记成功后仍需由现有资格与就绪服务核对，页面不会直接标记为可用于分析。</AppAlert>

    <section class="upload-section" aria-labelledby="upload-scope-title">
      <h3 id="upload-scope-title">确认数据范围</h3>
      <div class="lookup-grid">
        <label><span>农场</span><select v-model="selectedFarmId" :disabled="contextLocked"><option value="">请选择</option><option v-for="farm in farms" :key="farm.farm_id" :value="farm.farm_id">{{ farm.farm_name }}</option></select></label>
        <label><span>田块</span><select v-model="selectedFieldId" :disabled="contextLocked || !selectedFarmId"><option value="">请选择</option><option v-for="field in fields" :key="field.field_id" :value="field.field_id">{{ field.field_name }}</option></select></label>
        <label><span>生产季</span><select v-model="selectedSeasonId" :disabled="!selectedFieldId"><option value="">请选择真实生产季</option><option v-for="season in seasons" :key="season.season_id" :value="season.season_id">{{ season.season_name || season.year }}</option></select></label>
      </div>
      <dl class="scope-summary"><div><dt>农场</dt><dd>{{ selectedFarmLabel }}</dd></div><div><dt>田块</dt><dd>{{ selectedFieldLabel }}</dd></div><div><dt>生产季</dt><dd>{{ selectedSeasonLabel }}</dd></div></dl>
      <details v-if="!contextLocked" class="scope-management">
        <summary>管理登记范围</summary>
        <div class="management-grid">
          <div><input v-model="newFarmName" placeholder="新建农场名称" /><input v-model="newFarmRegion" placeholder="区域，可选" /><AppButton size="small" variant="secondary" :loading="creatingFarm" :disabled="!newFarmName.trim()" @click="handleCreateFarm">新建农场</AppButton></div>
          <div><input v-model="newFieldName" :disabled="!selectedFarmId" placeholder="新建田块名称" /><input v-model="newFieldArea" :disabled="!selectedFarmId" placeholder="面积 mu，可选" /><AppButton size="small" variant="secondary" :loading="creatingField" :disabled="!selectedFarmId || !newFieldName.trim()" @click="handleCreateField">新建田块</AppButton></div>
          <div><input v-model="newSeasonName" :disabled="!selectedFieldId" placeholder="生产季名称，可选" /><input v-model.number="newSeasonYear" :disabled="!selectedFieldId" type="number" min="2000" max="2100" /><AppButton size="small" variant="secondary" :loading="creatingSeason" :disabled="!selectedFieldId || !newSeasonYear" @click="handleCreateSeason">新建生产季</AppButton></div>
        </div>
      </details>
    </section>

    <form class="upload-section upload-form" @submit.prevent="handleUpload">
      <header><div><h3>登记信息</h3><p>当前上传能力仅支持既有 RGB GeoTIFF 契约。</p></div><AppStatus state="neutral">仅资产登记</AppStatus></header>
      <div class="form-grid">
        <label><span>影像名称</span><input v-model="assetName" required placeholder="例如：3 号田 2026-08-20 RGB" /></label>
        <label><span>作物</span><input v-model="crop" required /></label>
        <label><span>品种</span><input v-model="varietyName" placeholder="可选" /></label>
        <label><span>生育期</span><input v-model="growthStage" placeholder="例如：分蘖期" /></label>
        <label><span>采集日期</span><input v-model="captureDate" required type="date" /></label>
        <label><span>传感器类型</span><select v-model="sensorType"><option value="rgb_uav">RGB UAV</option><option value="rgb_handheld">RGB Handheld</option><option value="other_rgb">Other RGB</option></select></label>
        <label><span>文件类型</span><select v-model="fileType"><option value="geotiff">GeoTIFF</option><option value="tiff">TIFF</option></select></label>
      </div>
      <div class="file-grid">
        <label class="file-box"><span>RGB GeoTIFF</span><input required type="file" accept=".tif,.tiff" @change="handleImageChange" /><strong>{{ imageFile?.name || '选择 .tif / .tiff 文件' }}</strong><small v-if="imageFile">{{ formatFileSize(imageFile.size) }}</small></label>
        <label class="file-box"><span>田块边界 zip，可选</span><input type="file" accept=".zip" @change="handleBoundaryChange" /><strong>{{ boundaryFile?.name || '选择 Shapefile zip' }}</strong><small v-if="boundaryFile">{{ formatFileSize(boundaryFile.size) }}</small></label>
      </div>
      <AppAlert v-if="imageFile && imageFile.size > largeFileBytes" tone="warning" title="大文件上传">500MB 以上 GeoTIFF 可能需要较长时间；登记后可通过资产复用，减少重复上传。</AppAlert>
      <AppAlert v-if="errorMessage" tone="error" title="影像登记未完成">{{ errorMessage }}</AppAlert>
      <AppButton type="submit" :loading="uploading">上传并登记影像资产</AppButton>
    </form>

    <section v-if="lastAsset" class="upload-result" aria-live="polite">
      <header><div><h3>登记完成</h3><p>资产已登记；这不代表已经满足分析条件。</p></div><AppStatus state="success">登记成功</AppStatus></header>
      <dl><div><dt>影像资产</dt><dd>{{ lastAsset.asset_name }}</dd></div><div><dt>重复检查</dt><dd>{{ lastAsset.is_duplicate ? '已复用既有影像' : '新登记影像' }}</dd></div><div><dt>分析状态</dt><dd>{{ lastAsset.analysis_status || '待分析' }}</dd></div></dl>
      <details><summary>技术追溯信息</summary><dl><div><dt>资产追踪编号</dt><dd>{{ lastAsset.asset_id }}</dd></div><div><dt>文件校验追踪</dt><dd>{{ lastAsset.file_hash }}</dd></div><div><dt>复用资产追踪</dt><dd>{{ lastAsset.duplicate_of_asset_id || '无' }}</dd></div></dl></details>
      <p>内部存储路径不在前端展示；后续分析与下载继续使用受控链路。</p>
    </section>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  createFarm,
  createField,
  createSeason,
  listFarms,
  listFields,
  listSeasons,
  uploadImageryAsset,
} from '@/api/imagery'
import { ApiRequestError } from '@/api/client'
import { AppAlert, AppButton, AppStatus } from '@/design'
import type { Farm, Field, GrowingSeason, ImageryAsset } from '@/types/imagery'

const props = withDefaults(defineProps<{
  farmId?: string
  fieldId?: string
  seasonId?: string
  contextLocked?: boolean
}>(), {
  farmId: '',
  fieldId: '',
  seasonId: '',
  contextLocked: false,
})

const emit = defineEmits<{
  (e: 'uploaded', asset: ImageryAsset): void
}>()

const farms = ref<Farm[]>([])
const fields = ref<Field[]>([])
const seasons = ref<GrowingSeason[]>([])
const selectedFarmId = ref('')
const selectedFieldId = ref('')
const selectedSeasonId = ref('')

const lookupLoading = ref(false)
const creatingFarm = ref(false)
const creatingField = ref(false)
const creatingSeason = ref(false)
const uploading = ref(false)
const errorMessage = ref('')
const lastAsset = ref<ImageryAsset | null>(null)

const newFarmName = ref('')
const newFarmRegion = ref('')
const newFieldName = ref('')
const newFieldArea = ref('')
const newSeasonName = ref('')
const newSeasonYear = ref(new Date().getFullYear())

const assetName = ref('')
const crop = ref('rice')
const varietyName = ref('')
const growthStage = ref('')
const captureDate = ref(new Date().toISOString().slice(0, 10))
const sensorType = ref('rgb_uav')
const fileType = ref('geotiff')
const imageFile = ref<File | null>(null)
const boundaryFile = ref<File | null>(null)
const largeFileBytes = 500 * 1024 * 1024
const contextLocked = computed(() => props.contextLocked)

const selectedFarmLabel = computed(() => {
  if (!selectedFarmId.value) return '未选择'
  return farms.value.find((farm) => farm.farm_id === selectedFarmId.value)?.farm_name || '已关联农场'
})

const selectedFieldLabel = computed(() => {
  if (!selectedFieldId.value) return '未选择'
  return fields.value.find((field) => field.field_id === selectedFieldId.value)?.field_name || '已关联田块'
})

const selectedSeasonLabel = computed(() => {
  if (!selectedSeasonId.value) return '未选择'
  const season = seasons.value.find((item) => item.season_id === selectedSeasonId.value)
  return season?.season_name || String(season?.year || '') || '已关联种植季'
})

let uploadAbortController: AbortController | null = null

function formatFileSize(size: number) {
  if (size >= 1024 * 1024 * 1024) return `${(size / 1024 / 1024 / 1024).toFixed(2)} GB`
  if (size >= 1024 * 1024) return `${(size / 1024 / 1024).toFixed(1)} MB`
  if (size >= 1024) return `${(size / 1024).toFixed(1)} KB`
  return `${size} B`
}

function apiErrorText(err: unknown) {
  if (err instanceof ApiRequestError) {
    if (err.status === 0) return `后端暂不可用：${err.detail}`
    if (err.status === 403) return '当前用户无权访问该农场、田块或影像资产，请检查账号授权范围。'
    if (err.status === 400 || err.status === 422) {
      return `影像资产请求参数不完整或格式不符合要求：${err.detail}`
    }
    if (err.status === 404) {
      return '所选农场、田块、生育季或影像资产不存在，或当前 scope 下不可见。'
    }
    if (err.status === 409) {
      return `影像资产状态冲突或重复登记需要处理：${err.detail}`
    }
    if (err.status === 500 || err.status === 502) {
      return `后端或下游存储服务暂不可用：${err.detail}`
    }
    return `请求失败 ${err.status}：${err.detail}`
  }
  if (err instanceof Error && err.name === 'AbortError') return ''
  return '影像资产请求失败，请稍后重试。'
}

async function refreshLookups() {
  lookupLoading.value = true
  errorMessage.value = ''
  try {
    farms.value = await listFarms()
    if (contextLocked.value) {
      const authorizedFarm = farms.value.find((farm) => farm.farm_id === props.farmId)
      if (!authorizedFarm) throw new Error('当前田块所属农场不在授权范围内。')
      selectedFarmId.value = authorizedFarm.farm_id
      fields.value = await listFields({ farm_id: authorizedFarm.farm_id })
      const authorizedField = fields.value.find((field) => field.field_id === props.fieldId)
      if (!authorizedField) throw new Error('当前田块不在授权范围内。')
      selectedFieldId.value = authorizedField.field_id
      seasons.value = await listSeasons({ farm_id: authorizedFarm.farm_id, field_id: authorizedField.field_id })
      selectedSeasonId.value = props.seasonId && seasons.value.some((season) => season.season_id === props.seasonId)
        ? props.seasonId
        : ''
      return
    }
    if (selectedFarmId.value && !farms.value.some((farm) => farm.farm_id === selectedFarmId.value)) {
      selectedFarmId.value = ''
    }
    await refreshFields()
    await refreshSeasons()
  } catch (err) {
    const detail = apiErrorText(err)
    if (detail) errorMessage.value = detail
  } finally {
    lookupLoading.value = false
  }
}

async function refreshFields() {
  fields.value = selectedFarmId.value ? await listFields({ farm_id: selectedFarmId.value }) : []
  if (selectedFieldId.value && !fields.value.some((field) => field.field_id === selectedFieldId.value)) {
    selectedFieldId.value = ''
  }
}

async function refreshSeasons() {
  seasons.value = selectedFieldId.value
    ? await listSeasons({ farm_id: selectedFarmId.value, field_id: selectedFieldId.value })
    : []
  if (selectedSeasonId.value && !seasons.value.some((season) => season.season_id === selectedSeasonId.value)) {
    selectedSeasonId.value = ''
  }
}

async function handleCreateFarm() {
  creatingFarm.value = true
  errorMessage.value = ''
  try {
    const farm = await createFarm({
      farm_name: newFarmName.value.trim(),
      region_name: newFarmRegion.value.trim() || undefined,
    })
    farms.value = [farm, ...farms.value.filter((item) => item.farm_id !== farm.farm_id)]
    selectedFarmId.value = farm.farm_id
    newFarmName.value = ''
    newFarmRegion.value = ''
  } catch (err) {
    const detail = apiErrorText(err)
    if (detail) errorMessage.value = detail
  } finally {
    creatingFarm.value = false
  }
}

async function handleCreateField() {
  creatingField.value = true
  errorMessage.value = ''
  const areaValue = Number.parseFloat(newFieldArea.value)
  try {
    const field = await createField({
      farm_id: selectedFarmId.value,
      field_name: newFieldName.value.trim(),
      area_mu: Number.isFinite(areaValue) ? areaValue : undefined,
    })
    fields.value = [field, ...fields.value.filter((item) => item.field_id !== field.field_id)]
    selectedFieldId.value = field.field_id
    newFieldName.value = ''
    newFieldArea.value = ''
  } catch (err) {
    const detail = apiErrorText(err)
    if (detail) errorMessage.value = detail
  } finally {
    creatingField.value = false
  }
}

async function handleCreateSeason() {
  creatingSeason.value = true
  errorMessage.value = ''
  try {
    const season = await createSeason({
      farm_id: selectedFarmId.value,
      field_id: selectedFieldId.value,
      season_name: newSeasonName.value.trim() || undefined,
      year: newSeasonYear.value,
      crop: crop.value,
      variety_name: varietyName.value.trim() || undefined,
    })
    seasons.value = [season, ...seasons.value.filter((item) => item.season_id !== season.season_id)]
    selectedSeasonId.value = season.season_id
    newSeasonName.value = ''
  } catch (err) {
    const detail = apiErrorText(err)
    if (detail) errorMessage.value = detail
  } finally {
    creatingSeason.value = false
  }
}

function handleImageChange(event: Event) {
  const input = event.target as HTMLInputElement
  imageFile.value = input.files?.[0] ?? null
  if (!assetName.value && imageFile.value) {
    assetName.value = imageFile.value.name.replace(/\.(tif|tiff)$/i, '')
  }
}

function handleBoundaryChange(event: Event) {
  const input = event.target as HTMLInputElement
  boundaryFile.value = input.files?.[0] ?? null
}

async function handleUpload() {
  if (!selectedFarmId.value || !selectedFieldId.value || !selectedSeasonId.value) {
    errorMessage.value = '请先选择或新建农场、田块和生育季。'
    return
  }
  if (!imageFile.value) {
    errorMessage.value = '请选择 RGB GeoTIFF 文件。'
    return
  }

  uploadAbortController?.abort()
  uploadAbortController = new AbortController()
  uploading.value = true
  errorMessage.value = ''
  lastAsset.value = null
  try {
    const asset = await uploadImageryAsset(
      {
        image: imageFile.value,
        boundary: boundaryFile.value,
        farm_id: selectedFarmId.value,
        field_id: selectedFieldId.value,
        season_id: selectedSeasonId.value,
        asset_name: assetName.value.trim(),
        crop: crop.value.trim() || 'rice',
        variety_name: varietyName.value.trim() || undefined,
        growth_stage: growthStage.value.trim() || undefined,
        capture_date: captureDate.value,
        sensor_type: sensorType.value,
        file_type: fileType.value,
      },
      uploadAbortController.signal,
    )
    lastAsset.value = asset
    emit('uploaded', asset)
  } catch (err) {
    const detail = apiErrorText(err)
    if (detail) errorMessage.value = detail
  } finally {
    uploading.value = false
  }
}

watch(selectedFarmId, async () => {
  if (contextLocked.value) return
  selectedFieldId.value = ''
  selectedSeasonId.value = ''
  await refreshFields()
  await refreshSeasons()
})

watch(selectedFieldId, async () => {
  if (contextLocked.value) return
  selectedSeasonId.value = ''
  await refreshSeasons()
})

onMounted(() => {
  void refreshLookups()
})

onUnmounted(() => {
  uploadAbortController?.abort()
})
</script>

<style scoped>
.asset-upload-center { display: grid; gap: var(--v2-space-6); }
.section-head, .upload-form > header, .upload-result > header { align-items: flex-start; display: flex; gap: var(--v2-space-4); justify-content: space-between; }
.section-head > div, .upload-form > header > div, .upload-result > header > div { display: grid; gap: var(--v2-space-1); }
.section-head > div > span { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.asset-upload-center h2 { font: var(--v2-type-section-title); margin: 0; }
.asset-upload-center h3 { font: var(--v2-type-label); margin: 0; }
.asset-upload-center p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.upload-section { border-top: var(--v2-divider); display: grid; gap: var(--v2-space-4); padding-top: var(--v2-space-5); }
.lookup-grid, .form-grid { display: grid; gap: var(--v2-space-3); grid-template-columns: repeat(2, minmax(0, 1fr)); }
.asset-upload-center label { color: var(--v2-color-text-primary); display: grid; font: var(--v2-type-label); gap: var(--v2-space-2); min-width: 0; }
.asset-upload-center input, .asset-upload-center select { background: var(--v2-color-bg-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-primary); font: var(--v2-type-body); min-height: var(--v2-control-md); min-width: 0; padding: 0 var(--v2-space-3); width: 100%; }
.asset-upload-center input:focus-visible, .asset-upload-center select:focus-visible, .asset-upload-center summary:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.asset-upload-center input:disabled, .asset-upload-center select:disabled { background: var(--v2-color-bg-surface-secondary); color: var(--v2-color-text-tertiary); cursor: not-allowed; }
.scope-summary, .upload-result dl { display: grid; margin: 0; }
.scope-summary > div, .upload-result dl > div { align-items: baseline; border-bottom: var(--v2-divider); display: grid; gap: var(--v2-space-3); grid-template-columns: minmax(88px, auto) 1fr; padding: var(--v2-space-3) 0; }
.scope-summary dt, .upload-result dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.scope-summary dd, .upload-result dd { font: var(--v2-type-label); margin: 0; text-align: right; word-break: break-word; }
.scope-management { border-top: var(--v2-divider); padding-top: var(--v2-space-3); }
.scope-management summary, .upload-result summary { color: var(--v2-color-text-secondary); cursor: pointer; font: var(--v2-type-label); }
.management-grid { display: grid; gap: var(--v2-space-5); margin-top: var(--v2-space-4); }
.management-grid > div { display: grid; gap: var(--v2-space-2); grid-template-columns: repeat(2, minmax(0, 1fr)); }
.management-grid :deep(.app-button) { grid-column: 1 / -1; justify-self: start; }
.file-grid { display: grid; gap: var(--v2-space-3); grid-template-columns: repeat(2, minmax(0, 1fr)); }
.file-box { background: var(--v2-color-bg-surface-secondary); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); padding: var(--v2-space-4); }
.file-box input { background: transparent; border: 0; min-height: auto; padding: 0; }
.file-box strong { font: var(--v2-type-label); overflow-wrap: anywhere; }
.file-box small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.upload-form > :deep(.app-button) { justify-self: start; }
.upload-result { border-top: var(--v2-divider); display: grid; gap: var(--v2-space-4); padding-top: var(--v2-space-5); }
.upload-result details { border-top: var(--v2-divider); padding-top: var(--v2-space-3); }
.upload-result details dl { margin-top: var(--v2-space-3); }

@media (max-width: 767px) {
  .section-head, .upload-form > header, .upload-result > header { flex-direction: column; }
  .lookup-grid, .form-grid, .file-grid, .management-grid > div { grid-template-columns: 1fr; }
}
</style>
