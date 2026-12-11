<template>
  <section class="weather-authority pw-stack" :aria-label="`${fieldName}天气来源`">
    <div class="pw-section-caption"><h3>{{ fieldName }} · 天气来源</h3><span class="pw-tag" :class="{ 'pw-tag--blocked': !record?.ready }">{{ record?.ready ? '来源已确认' : '暂不能执行' }}</span></div>
    <p v-if="error" role="alert" class="pw-notice">{{ error }}</p>
    <p v-if="record && !record.credential_present" class="pw-notice">尚未配置授权天气凭据。可先保存来源合同，配置完成后须重新确认。</p>
    <p v-else-if="record && !record.ready" class="pw-notice">天气来源或运行配置需要重新核验。</p>
    <p v-if="!record" class="pw-muted">{{ busy ? '正在核验天气来源…' : '天气来源未核验，暂不能执行。' }}</p>
    <template v-if="record">
      <dl class="pw-facts">
        <div><dt>天气服务</dt><dd>VisualCrossing · 严格天气模式</dd></div>
        <div><dt>坐标来源</dt><dd>登记田块中心点 · {{ coordinate(record.latitude) }} / {{ coordinate(record.longitude) }}</dd></div>
        <template v-if="record.current">
          <div><dt>来源 / 版本</dt><dd>{{ record.current.source_ref }} / {{ record.current.source_version }}</dd></div>
          <div><dt>确认人 / 时间</dt><dd>{{ record.current.confirmed_by }} / {{ record.current.confirmed_at }}</dd></div>
          <div><dt>授权请求日期</dt><dd>{{ record.current.requested_start }} 至 {{ record.current.requested_end }}</dd></div>
        </template>
      </dl>
      <p class="pw-muted">来源确认不代表天气已获取或已适用于实际农田。实际覆盖由运行时核验。</p>
      <p v-if="!record.can_confirm" class="pw-muted">当前权限仅可查看来源记录。</p>
      <details v-if="record.can_confirm && !locked" class="pw-provenance">
        <summary>{{ record.current ? '更新或撤销天气来源' : '确认天气来源合同' }}</summary>
        <form class="pw-stack" @submit.prevent.stop="save">
          <p class="pw-muted">使用公制单位及服务返回的当地时区。请求范围为播种日起至明确生育天数，再加合同规定的 12 天；请核对来源后填写。</p>
          <label class="pw-control"><span>已确认的生育天数</span><input v-model.number="growthDays" type="number" min="1" max="365" step="1" required /></label>
          <label class="pw-control"><span>授权日期起</span><input v-model="coverageStart" type="date" required /></label>
          <label class="pw-control"><span>授权日期止</span><input v-model="coverageEnd" type="date" required /></label>
          <label class="pw-control"><span>来源记录编号</span><input v-model.trim="source" placeholder="source:approved-record" required maxlength="88" /></label>
          <label class="pw-control"><span>来源版本</span><input v-model.trim="version" placeholder="已批准的版本编号" required maxlength="64" /></label>
          <button class="pw-secondary" :disabled="busy" type="submit">保存天气来源确认</button>
        </form>
        <form v-if="record.current" class="pw-stack" @submit.prevent.stop="revoke">
          <label class="pw-control"><span>撤销原因</span><select v-model="reason" required><option value="">请选择</option><option value="source_changed">来源已变化</option><option value="credential_revoked">凭据授权已撤销</option><option value="permission_revoked">确认权限已撤销</option><option value="incorrect_confirmation">原确认有误</option></select></label>
          <button type="submit" class="pw-danger" :disabled="busy">撤销天气来源确认</button>
        </form>
      </details>
      <details v-if="record.history.length" class="pw-provenance"><summary>确认历史（{{ record.history.length }}）</summary><ul><li v-for="item in record.history" :key="item.version">{{ item.confirmed_at }} · {{ item.confirmed_by }} · {{ item.source_version }} · {{ item.invalidated_at ? '已失效' : '当前确认' }}</li></ul></details>
    </template>
    <button type="button" class="pw-secondary" :disabled="busy" @click="refresh">重新核验天气来源</button>
  </section>
</template>
<script setup lang="ts">
import { ref, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { readWeatherAuthority, confirmWeatherAuthority, revokeWeatherAuthority, type WeatherAuthority } from '@/api/weatherAuthority'
const props = defineProps<{ seasonId: string; fieldId: string; fieldName: string; locked?: boolean }>()
const emit = defineEmits<{ (event: 'changed'): void }>()
const auth = useAuthStore(), record = ref<WeatherAuthority | null>(null), busy = ref(false), error = ref('')
const growthDays = ref<number | ''>(''), coverageStart = ref(''), coverageEnd = ref(''), source = ref(''), version = ref(''), reason = ref('')
let epoch = 0
function coordinate(value: number | null) { return value === null ? '未登记' : value.toFixed(6) }
async function action(run: () => Promise<WeatherAuthority>, changed = false) {
  const ticket = ++epoch; busy.value = true; error.value = ''
  try {
    const result = await run(); if (ticket !== epoch) return
    const old = record.value
    record.value = result
    if (changed || old?.expected_version !== result.expected_version || old?.ready !== result.ready) emit('changed')
  } catch {
    if (ticket !== epoch) return
    record.value = null; emit('changed'); error.value = '天气来源核验未完成，请检查权限、日期范围与来源版本后重试。'
  } finally { if (ticket === epoch) busy.value = false }
}
function refresh() { if (props.seasonId && props.fieldId) return action(() => readWeatherAuthority(props.seasonId, props.fieldId)) }
function save() {
  if (!record.value?.can_confirm || busy.value || props.locked) return
  return action(() => confirmWeatherAuthority(props.seasonId, props.fieldId, {
    expected_version: record.value?.expected_version, provider: 'visualcrossing', credential_ref: 'env:VISUAL_CROSSING_API_KEY',
    coordinate_source: 'fields.centroid_lat_lon', latitude: record.value?.latitude, longitude: record.value?.longitude,
    timezone: 'provider_location', unit_group: 'metric', date_policy: 'sowing_growth_plus_12_days_v1', growth_days: growthDays.value,
    coverage_start: coverageStart.value, coverage_end: coverageEnd.value, source_ref: source.value, source_version: version.value,
  }), true)
}
function revoke() {
  if (!record.value?.can_confirm || !record.value.expected_version || !reason.value || busy.value || props.locked) return
  const expected = record.value.expected_version
  return action(() => revokeWeatherAuthority(props.seasonId, props.fieldId, expected, reason.value), true)
}
watch([() => props.seasonId, () => props.fieldId, () => auth.requestEpoch], () => {
  epoch++; record.value = null; growthDays.value = ''; coverageStart.value = ''; coverageEnd.value = ''; source.value = ''; version.value = ''; reason.value = ''; void refresh()
}, { immediate: true })
</script>
<style scoped>
.weather-authority { min-width:0; margin-top:24px; }.weather-authority dd,.weather-authority li { overflow-wrap:anywhere; }.weather-authority form { margin:16px 0; }.weather-authority input { min-width:0; max-width:100%; }
</style>
