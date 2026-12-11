<template>
  <div class="expert-index">
    <AppPageHeader variant="entity" title="专业工具" description="选择一个明确的专业工作流。工具始终使用已授权的生产范围、数据和受控执行链。"><template #eyebrow>生产工作流</template></AppPageHeader>
    <AppAlert v-if="health.error.value" tone="warning" title="工具状态未能完整加载">{{ health.error.value }}</AppAlert>
    <main aria-label="专业工具">
      <section v-for="group in groups" :key="group.archetype" class="expert-index__group" :aria-labelledby="`archetype-${group.archetype}`">
        <header><span>{{ group.eyebrow }}</span><h2 :id="`archetype-${group.archetype}`">{{ group.title }}</h2><p>{{ group.description }}</p></header>
        <div class="expert-index__rows">
          <article v-for="tool in group.tools" :key="tool.key" class="tool-row">
            <component :is="iconFor(tool.key)" :size="21" aria-hidden="true" />
            <div><h3>{{ tool.indexTitle }}</h3><p>{{ tool.purpose }}</p><p class="tool-row__requirements">{{ requirements(tool) }} · {{ readiness(tool) }}</p><ToolHealthIndicator :loading="health.loading.value" :availability="health.items.value[tool.key]" /></div>
            <AppButton size="small" @click="open(tool)">进入工作区</AppButton>
          </article>
        </div>
      </section>
    </main>
  </div>
</template>
<script setup lang="ts">
import type { Component } from 'vue'
import { useRouter } from 'vue-router'
import { CalendarDays, Image, Layers3, Satellite, Sprout } from '@lucide/vue'
import { AppAlert, AppButton, AppPageHeader } from '@/design'
import type { ExpertToolArchetype, ExpertToolKey } from '@/domain/expert'
import { EXPERT_TOOL_CONFIGS, EXPERT_TOOL_KEYS, type ExpertToolConfig } from '@/presentation/config/expertToolConfigs'
import { useExpertHealth } from '@/presentation/composables/useExpertHealth'
import ToolHealthIndicator from '@/presentation/components/expert/ToolHealthIndicator.vue'
import { useContextStore } from '@/stores/context'
const router = useRouter(); const health = useExpertHealth(); const tools = EXPERT_TOOL_KEYS.map(key => EXPERT_TOOL_CONFIGS[key]); const icons: Record<ExpertToolKey, Component> = { cultivation: Sprout, phenology: CalendarDays, rgb: Image, multispectral: Layers3, satellite: Satellite }
const context = useContextStore()
const groupCopy: Record<ExpertToolArchetype, { eyebrow: string; title: string; description: string }> = { planning: { eyebrow: '规划', title: '生产规划', description: '围绕生产范围组织阶段化方案。' }, prediction: { eyebrow: '预测', title: '生产进程预测', description: '使用已确认的生产季信息预测进程。' }, spatial_prescription: { eyebrow: '空间追肥', title: '追肥处方', description: '使用对应的真实数据和受控用量生成处方。' } }
const groups = (['planning', 'prediction', 'spatial_prescription'] as ExpertToolArchetype[]).map(archetype => ({ archetype, ...groupCopy[archetype], tools: tools.filter(tool => tool.archetype === archetype) }))
function iconFor(key: ExpertToolKey) { return icons[key] }
function open(tool: ExpertToolConfig) { void router.push({ name: tool.routeName }) }
function requirements(tool: ExpertToolConfig) { return tool.requiresAoi ? '需要农场、生产季和已确认 AOI' : tool.assetModality ? `需要农场、田块、生产季和${tool.assetModality === 'rgb' ? 'RGB 影像' : '多光谱影像'}` : '需要农场、田块和生产季' }
function readiness(tool: ExpertToolConfig) {
  if (health.loading.value) return '正在确认条件'
  if (!health.items.value[tool.key]?.available) return '当前不可用'
  if (!context.selection.farmId || !context.selection.seasonId || (tool.requiresField && !context.selection.fieldId)) return '需补全生产范围'
  return tool.assetModality || tool.requiresAoi ? '进入后确认数据条件' : '可进入工作区'
}
</script>
<style scoped>
.expert-index { box-sizing: border-box; display: grid; gap: var(--v2-space-8); margin: 0 auto; max-width: var(--v2-content-wide); min-height: 100%; padding: var(--v2-space-7); }
.expert-index main { display: grid; gap: var(--app-space-10); }
.expert-index__group { background: var(--v2-color-group-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); display: grid; gap: var(--app-space-4); padding: var(--v2-space-5) var(--v2-space-6); }
.expert-index__group > header { display: grid; gap: var(--app-space-1); max-width: 70ch; }
.expert-index__group > header span { color: var(--app-color-primary); font-size: var(--app-type-label-size); font-weight: 650; text-transform: uppercase; }
.expert-index__group h2 { font: var(--v2-type-section-heading); margin: 0; }
.expert-index__group > header p { color: var(--app-color-text-secondary); margin: 0; }
.expert-index__rows { border-top: var(--v2-divider); display: grid; }.tool-row { align-items: center; border-bottom: var(--v2-divider); display: grid; gap: var(--v2-space-4); grid-template-columns: auto minmax(0, 1fr) auto; padding: var(--v2-space-5) var(--v2-space-2); transition: background var(--v2-motion-fast) var(--v2-motion-ease-standard); }.tool-row:hover { background: var(--v2-color-interactive-surface); }.tool-row > svg { color: var(--v2-color-brand-primary); }.tool-row h3 { font: var(--v2-type-group-title); margin: 0; }.tool-row p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: var(--v2-space-1) 0 var(--v2-space-3); }.tool-row .tool-row__requirements { color: var(--v2-color-text-tertiary); font: var(--v2-type-label); margin-bottom: var(--v2-space-2); }
@media (max-width: 767px) { .expert-index { gap: var(--v2-space-6); padding: var(--v2-space-4) var(--v2-space-3) 92px; }.expert-index main { gap: var(--v2-space-7); }.expert-index__group { padding: var(--v2-space-4); }.tool-row { align-items: start; grid-template-columns: auto minmax(0, 1fr); }.tool-row :deep(.app-button) { grid-column: 2; justify-self: start; } }
</style>
