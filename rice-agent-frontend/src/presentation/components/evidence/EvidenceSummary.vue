<template>
  <section class="evidence-summary" aria-labelledby="evidence-summary-title">
    <h3 id="evidence-summary-title">依据摘要</h3>
    <dl>
      <div><dt>已登记依据</dt><dd>{{ evidence.length }} 条</dd></div>
      <div v-if="pageLevelCount"><dt>可信页码</dt><dd>{{ pageLevelCount }} 条</dd></div>
      <div v-if="sourceOnlyCount"><dt>来源级引用</dt><dd>{{ sourceOnlyCount }} 条</dd></div>
    </dl>
    <p v-if="!evidence.length">当前成果没有返回可核验的知识来源，页面不会补造引用或页码。</p>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import type { EvidenceForUser } from '@/domain/evidence'
const props = defineProps<{ evidence: readonly EvidenceForUser[] }>()
const pageLevelCount = computed(() => props.evidence.filter(item => item.capability === 'PAGE_LEVEL').length)
const sourceOnlyCount = computed(() => props.evidence.length - pageLevelCount.value)
</script>

<style scoped>
.evidence-summary { display: grid; gap: var(--v2-space-3); }
.evidence-summary h3 { font: var(--v2-type-label); margin: 0; }
.evidence-summary dl { display: grid; gap: var(--v2-space-2); margin: 0; }
.evidence-summary dl > div { display: flex; gap: var(--v2-space-3); justify-content: space-between; }
.evidence-summary dt, .evidence-summary p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.evidence-summary dd { font: var(--v2-type-label); margin: 0; }
</style>
