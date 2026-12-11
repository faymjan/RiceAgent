<template>
  <section class="source-authority pw-stack" aria-label="权威来源确认">
    <div class="pw-section-caption"><h3>{{ kind === 'm3m' ? '波段映射来源' : '栽培制度来源' }}</h3><span class="pw-tag" :class="{ 'pw-tag--blocked': !record?.ready }">{{ record?.ready ? '已确认' : '待确认' }}</span></div>
    <p v-if="error" class="pw-notice" role="alert">{{ error }}</p>
    <p v-if="!record" class="pw-muted">{{ busy ? '正在读取来源…' : '来源未核验，暂不能执行。' }}</p>
    <template v-if="record">
      <dl v-if="record.current" class="pw-facts">
        <div><dt>确认人 / 角色</dt><dd>{{ record.current.confirmed_by }} / {{ record.current.confirmer_role }}</dd></div>
        <div><dt>来源 / 版本</dt><dd>{{ record.current.source_ref }} / {{ record.current.source_version }}</dd></div>
        <div><dt>确认时间</dt><dd>{{ record.current.confirmed_at }}</dd></div>
        <div><dt>确认版本</dt><dd>{{ record.current.version }}</dd></div>
        <div v-if="kind === 'planting'"><dt>栽培制度</dt><dd>{{ record.business_value }} → {{ record.current.canonical_value }}</dd></div>
        <div v-for="(index, role) in record.current.roles" :key="role"><dt>{{ role }}</dt><dd>第 {{ index }} 波段</dd></div>
      </dl>
      <p v-else class="pw-notice">需要有本农场管理权限的人员核对来源后确认。文件、范围或来源变更后须重新核验。</p>
      <p v-if="!record.can_confirm" class="pw-muted">当前权限仅可查看来源记录。</p>
      <details v-if="record.can_confirm && !locked" class="pw-provenance">
        <summary>{{ record.ready ? '更新或撤销确认' : '确认权威来源' }}</summary>
        <form class="pw-stack" @submit.prevent="save">
          <label v-if="kind === 'planting'" class="pw-control"><span>业务栽培制度</span><select v-model="business" required><option value="">请核对后选择</option><option v-for="choice in record.business_choices" :key="choice" :value="choice">{{ choice }}</option></select><small>登记原值：{{ record.business_value || '未登记' }}；不会从生产季名称推断。</small></label>
          <template v-else><p class="pw-muted">请按来源文件明确填写 R / G / RE / NIR 的波段序号（从 1 起，各不相同）。</p><div class="pw-fields"><label v-for="role in roles" :key="role" class="pw-control"><span>{{ role }} 波段序号</span><input v-model.number="indices[role]" type="number" min="1" max="4" step="1" required /></label></div><small class="authority-hash">资产 SHA256：{{ record.asset_hash }}</small></template>
          <label class="pw-control"><span>来源记录编号</span><input v-model.trim="source" required minlength="3" maxlength="256" placeholder="填写可追溯的来源编号" /></label>
          <label class="pw-control"><span>来源版本</span><input v-model.trim="version" required maxlength="128" placeholder="填写已核对的来源版本" /></label>
          <button class="pw-secondary" type="submit" :disabled="busy">保存来源确认</button>
        </form>
        <form v-if="record.current" class="pw-stack" @submit.prevent="revoke"><label class="pw-control"><span>撤销原因</span><input v-model.trim="reason" required minlength="3" maxlength="256" /></label><button class="pw-danger" type="submit" :disabled="busy">撤销当前确认</button></form>
      </details>
      <details v-if="record.history.length" class="pw-provenance"><summary>查看确认历史（{{ record.history.length }}）</summary><ul><li v-for="item in record.history" :key="item.version">{{ item.confirmed_at }} · {{ item.confirmed_by }} · {{ item.source_version }}<small>{{ item.invalidated_at ? `已失效：${item.invalidation_reason}` : '当前确认' }}</small></li></ul></details>
    </template>
    <button v-if="!busy" class="pw-secondary" type="button" @click="refresh">重新核验来源</button>
  </section>
</template>
<script setup lang="ts">
import { ref, reactive, watch } from 'vue'
import { useAuthStore } from '@/stores/auth'
import { ApiRequestError } from '@/api/client'
import { readSourceAuthority, confirmSourceAuthority, revokeSourceAuthority, type SourceAuthority } from '@/api/sourceAuthority'
const props = defineProps<{ kind: 'planting' | 'm3m'; resourceId: string; locked?: boolean }>()
const emit = defineEmits<{ (event: 'changed'): void }>()
const auth = useAuthStore(), record = ref<SourceAuthority | null>(null), busy = ref(false), error = ref('')
const business = ref(''), source = ref(''), version = ref(''), reason = ref('')
const roles = ['R', 'G', 'RE', 'NIR'], indices = reactive<Record<string, number | ''>>({ R: '', G: '', RE: '', NIR: '' })
let epoch = 0
async function action(run: () => Promise<SourceAuthority>, changed = false) {
  const ticket = ++epoch; busy.value = true; error.value = ''
  try {
    const result = await run(); if (ticket !== epoch) return
    const previous = record.value?.expected_version
    record.value = result
    if (changed || previous !== result.expected_version) emit('changed')
  } catch (err) {
    if (ticket !== epoch) return
    record.value = null; emit('changed')
    error.value = err instanceof ApiRequestError && err.status === 409 ? '来源或确认版本已变化，请重新核验后再确认。' : '来源核验未完成，请检查权限与连接后重试。'
  } finally { if (ticket === epoch) busy.value = false }
}
function refresh() { if (props.resourceId) return action(() => readSourceAuthority(props.kind, props.resourceId)) }
function save() {
  if (!record.value?.can_confirm || busy.value || props.locked) return
  const body = { expected_version: record.value.expected_version, source_ref: source.value, source_version: version.value,
    ...(props.kind === 'planting' ? { business_value: business.value } : { asset_hash: record.value.asset_hash, roles: { ...indices } }) }
  return action(() => confirmSourceAuthority(props.kind, props.resourceId, body), true)
}
function revoke() {
  if (!record.value?.can_confirm || !record.value.expected_version || busy.value || props.locked) return
  const expected = record.value.expected_version
  return action(() => revokeSourceAuthority(props.kind, props.resourceId, expected, reason.value), true)
}
watch([() => props.resourceId, () => props.kind, () => auth.requestEpoch], () => {
  epoch++; record.value = null; business.value = ''; source.value = ''; version.value = ''; reason.value = ''
  roles.forEach(role => { indices[role] = '' }); void refresh()
}, { immediate: true })
</script>
<style scoped>
.source-authority { min-width:0; margin-top:16px; }.source-authority dd,.authority-hash { overflow-wrap:anywhere; }.source-authority form { margin:16px 0; }.source-authority li { margin:12px 0; overflow-wrap:anywhere; }.source-authority li small { display:block; }
</style>
