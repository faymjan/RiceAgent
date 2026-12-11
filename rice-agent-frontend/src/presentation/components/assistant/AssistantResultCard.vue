<template>
  <section v-if="result.readable" class="result-card" aria-labelledby="assistant-result-title">
    <header class="result-card__header">
      <span><FileCheck2 :size="20" aria-hidden="true" /></span>
      <div><small>已有成果</small><strong id="assistant-result-title">{{ result.title }}</strong><p>{{ result.summary }}</p></div>
    </header>
    <dl v-if="result.metrics.length" class="result-card__metrics">
      <div v-for="metric in result.metrics.slice(0, 3)" :key="metric.label" :class="{ 'result-card__metric--emphasis': metric.emphasis }"><dt>{{ metric.label }}</dt><dd>{{ metric.value }}</dd></div>
    </dl>
    <p class="result-card__reuse">成果仅在当前已授权的田块、生产季与结果身份匹配时展示。</p>
    <footer class="result-card__actions">
      <AppButton size="small" @click="emit('view-result', result.resultId)">打开完整结果</AppButton>
      <AppButton size="small" variant="secondary" @click="emit('explain')">解释结果</AppButton>
      <AppButton size="small" variant="ghost" @click="emit('fresh')">重新分析</AppButton>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { FileCheck2 } from '@lucide/vue'
import { AppButton } from '@/design'
import type { AssistantResultPresentation } from '@/domain/assistant'

defineProps<{ result: AssistantResultPresentation }>()
const emit = defineEmits<{ (event: 'view-result', resultId: string): void; (event: 'fresh'): void; (event: 'explain'): void }>()
</script>

<style scoped>
.result-card { background: var(--v2-color-object-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); display: grid; gap: var(--v2-space-4); margin-top: var(--v2-space-4); padding: var(--v2-space-4); }
.result-card__header { align-items: flex-start; display: flex; gap: var(--v2-space-3); }
.result-card__header > span { align-items: center; background: var(--v2-color-data-soft); border-radius: var(--v2-radius-pill); color: var(--v2-color-data-strong); display: inline-flex; flex: 0 0 auto; height: 38px; justify-content: center; width: 38px; }
.result-card__header div { display: grid; gap: var(--v2-space-1); }
.result-card__header small { color: var(--v2-color-data-strong); font: var(--v2-type-caption); }
.result-card__header strong { font: var(--v2-type-section-title); }
.result-card__header p, .result-card__reuse { color: var(--v2-color-text-secondary); font: var(--v2-type-body); line-height: var(--v2-type-body-line-height); margin: 0; }
.result-card__reuse { border-top: var(--v2-divider); font: var(--v2-type-caption); padding-top: var(--v2-space-3); }
.result-card__metrics { display: grid; gap: 0; grid-template-columns: repeat(2, minmax(0, 1fr)); margin: 0; }
.result-card__metrics > div { border-left: 1px solid var(--app-color-border); display: grid; gap: var(--v2-space-1); padding: 0 var(--v2-space-4); }
.result-card__metrics > div:first-child { border-left: 0; padding-left: 0; }
.result-card__metrics dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.result-card__metrics dd { color: var(--v2-color-text-primary); font: var(--v2-type-body-large); font-weight: 650; margin: 0; }
.result-card__metric--emphasis dd { color: var(--v2-color-data-strong); }
.result-card__actions { display: flex; flex-wrap: wrap; gap: var(--v2-space-2); }
@media (max-width: 767px) { .result-card__metrics { grid-template-columns: 1fr; }.result-card__metrics > div { border-left: 0; border-top: var(--v2-divider); padding: var(--v2-space-3) 0; }.result-card__metrics > div:first-child { border-top: 0; padding-top: 0; } }
</style>
