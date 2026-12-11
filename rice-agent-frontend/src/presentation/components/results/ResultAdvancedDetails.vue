<template><section class="result-advanced"><header><Wrench :size="20" aria-hidden="true" /><div><h2>高级详情</h2><p>用于排障和审计的真实技术信息，默认不会出现在普通结果视图。</p></div></header><dl><div v-for="item in items" :key="`${item.label}:${item.value}`"><dt>{{ safe(item.label) }}</dt><dd>{{ safe(item.value) }}</dd></div></dl></section></template>
<script setup lang="ts">
import { Wrench } from '@lucide/vue'
import type { ResultTechnicalItem } from '@/domain/result'
import { presentTechnicalText } from '@/adapters/assistantText'
defineProps<{ items: ResultTechnicalItem[] }>()
function safe(value: string) { return presentTechnicalText(value) }
</script>
<style scoped>
.result-advanced { display: grid; gap: var(--app-space-6); }
.result-advanced header { align-items: flex-start; display: flex; gap: var(--app-space-3); }
.result-advanced header > svg { color: var(--app-color-warning); }
.result-advanced h2 { font-size: var(--app-type-h3-size); margin: 0; }
.result-advanced p { color: var(--app-color-text-secondary); margin: var(--app-space-1) 0 0; }
.result-advanced dl { display: grid; gap: var(--app-space-2); margin: 0; }
.result-advanced dl > div { border-bottom: 1px solid var(--app-color-border); display: grid; gap: var(--app-space-2); grid-template-columns: minmax(140px, .34fr) minmax(0, 1fr); padding: var(--app-space-3) 0; }
.result-advanced dt { color: var(--app-color-text-muted); }.result-advanced dd { margin: 0; overflow-wrap: anywhere; }
@media (max-width: 767px) { .result-advanced dl > div { grid-template-columns: 1fr; } }
</style>
