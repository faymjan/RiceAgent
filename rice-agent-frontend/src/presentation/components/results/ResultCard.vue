<template>
  <article class="result-card" role="link" tabindex="0" :aria-label="`打开成果：${result.title}`" @click="emit('view', result.resultId)" @keydown.enter="emit('view', result.resultId)" @keydown.space.prevent="emit('view', result.resultId)">
    <div class="result-card__icon" aria-hidden="true"><MapPinned v-if="result.kind === 'fertilizer'" :size="22" /><FileCheck2 v-else :size="22" /></div>
    <div class="result-card__body">
      <div class="result-card__heading"><div><h2>{{ result.title }}</h2><p>{{ result.fieldLabel }} · {{ result.seasonLabel }}</p></div><AppStatus state="success">{{ result.readabilityStatusLabel }}</AppStatus></div>
      <p class="result-card__summary">{{ result.summary }}</p>
      <dl v-if="primaryMetrics.length" class="result-card__metrics"><div v-for="metric in primaryMetrics" :key="metric.label"><dt>{{ metric.label }}</dt><dd>{{ metric.value }}</dd></div></dl>
      <footer><span>{{ timeLabel(result.generatedAt) }}</span><AppButton size="small" @click.stop="emit('view', result.resultId)">查看成果</AppButton></footer>
    </div>
  </article>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { FileCheck2, MapPinned } from '@lucide/vue'
import { AppButton, AppStatus } from '@/design'
import type { ResultPresentation } from '@/domain/result'

const props = defineProps<{ result: ResultPresentation }>()
const emit = defineEmits<{ (event: 'view', resultId: string): void }>()
const primaryMetrics = computed(() => props.result.metrics.filter(item => item.emphasis || item.label === '执行范围').slice(0, 2))
function timeLabel(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '生成时间未登记' : `生成于 ${date.toLocaleString('zh-CN')}`
}
</script>

<style scoped>
.result-card { cursor: pointer; display: grid; gap: var(--v2-space-4); grid-template-columns: auto minmax(0, 1fr); margin-inline: calc(var(--v2-space-4) * -1); padding: var(--v2-space-5) var(--v2-space-4); transition: background var(--v2-motion-fast) var(--v2-motion-ease-standard); }
.result-card:hover { background: var(--v2-color-interactive-surface); }
.result-card:focus-visible { outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.result-card__icon { align-items: center; background: var(--app-color-success-subtle); border-radius: var(--app-radius-3); color: var(--app-color-success); display: flex; height: 46px; justify-content: center; width: 46px; }
.result-card__body { display: grid; gap: var(--app-space-4); min-width: 0; }
.result-card__heading { align-items: flex-start; display: flex; gap: var(--app-space-4); justify-content: space-between; }
.result-card h2 { font: var(--v2-type-group-title); margin: 0; }
.result-card__heading p, .result-card__summary, .result-card footer span { color: var(--app-color-text-secondary); margin: var(--app-space-1) 0 0; }
.result-card__summary { line-height: var(--app-type-body-line-height); }
.result-card__metrics { display: flex; flex-wrap: wrap; gap: 0; margin: 0; }
.result-card__metrics > div { border-left: 1px solid var(--app-color-border); min-width: 180px; padding: 0 var(--app-space-4); }
.result-card__metrics > div:first-child { border-left: 0; padding-left: 0; }
.result-card dt { color: var(--app-color-text-muted); font-size: var(--app-type-caption-size); }
.result-card dd { font-size: var(--app-type-body-large-size); font-weight: 600; margin: var(--app-space-1) 0 0; }
.result-card footer { align-items: center; display: flex; gap: var(--app-space-3); justify-content: space-between; }
.result-card footer span { font-size: var(--app-type-caption-size); margin: 0; }
@media (max-width: 767px) { .result-card { grid-template-columns: 1fr; padding-block: var(--v2-space-4); } .result-card__heading, .result-card footer { align-items: flex-start; flex-direction: column; } .result-card__metrics > div { border-left: 0; border-top: 1px solid var(--app-color-border); padding: var(--app-space-3) 0; width: 100%; }.result-card__metrics > div:first-child { border-top: 0; padding-top: 0; } }
</style>
