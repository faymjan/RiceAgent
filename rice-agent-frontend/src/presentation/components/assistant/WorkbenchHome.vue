<template>
  <section class="workbench-home" aria-labelledby="workbench-home-title">
    <div class="workbench-home__stage">
      <header class="workbench-home__hero">
        <span class="workbench-home__ai-mark" aria-hidden="true"><Bot :size="25" :stroke-width="1.8" /></span>
        <h1 id="workbench-home-title">今天想完成什么生产任务？</h1>
        <p>通用咨询可直接开始；专业分析会先检查当前上下文、可用数据与已有成果。</p>
        <button v-if="contextSummary" type="button" class="workbench-home__context" @click="emit('open-context')">
          <MapPinned :size="16" aria-hidden="true" />
          <span>{{ contextSummary }}</span>
          <ChevronRight :size="15" aria-hidden="true" />
        </button>
      </header>

      <div class="workbench-home__composer"><slot name="composer" /></div>

      <section class="workbench-home__goals" aria-labelledby="quick-goals-title">
        <h2 id="quick-goals-title">可以从这里开始</h2>
        <div>
          <button v-for="goal in quickGoals" :key="goal.label" type="button" @click="emit('prompt', goal.prompt)">
            <component :is="goal.icon" :size="17" aria-hidden="true" />
            <span>{{ goal.label }}</span>
            <ArrowUpRight :size="15" aria-hidden="true" />
          </button>
        </div>
      </section>
    </div>
  </section>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { ArrowUpRight, BookOpenCheck, Bot, ChartNoAxesCombined, ChevronRight, Database, FileSearch, Leaf, MapPinned, Route, Sprout } from '@lucide/vue'
import type { WorkspaceAsset, WorkspaceResult, WorkspaceTask } from '@/types/agentWorkspace'

const props = withDefaults(defineProps<{
  displayName?: string
  contextSummary: string
  contextComplete?: boolean
  assets?: WorkspaceAsset[]
  tasks?: WorkspaceTask[]
  results?: WorkspaceResult[]
}>(), { displayName: '', contextComplete: false, assets: () => [], tasks: () => [], results: () => [] })

const emit = defineEmits<{
  (event: 'prompt', value: string): void
  (event: 'open-context'): void
  (event: 'view-task', id: string): void
  (event: 'view-result', id: string): void
}>()

const quickGoals = computed(() => {
  if (!props.contextComplete) return [
    { label: '咨询生产问题', prompt: '我想咨询一个水稻生产问题，请先帮我梳理关键判断条件。', icon: Sprout },
    { label: '制定栽培计划', prompt: '请说明制定水稻栽培计划需要哪些田块与生产季信息。', icon: Route },
    { label: '查询水稻知识', prompt: '我想查询一个水稻生产问题，并查看可信资料依据。', icon: BookOpenCheck },
  ]
  if (props.results.length) return [
    { label: '解释最近成果', prompt: '请解释当前田块最近的真实成果，先说明关键结论，再说明我需要关注什么。', icon: ChartNoAxesCombined },
    { label: '查看成果依据', prompt: '请说明最近成果使用了哪些可信资料依据，并区分页级引用与仅来源级引用。', icon: FileSearch },
    { label: '规划下一步', prompt: '请结合当前田块和最近成果，给出下一步可执行的生产行动。', icon: Route },
  ]
  return [
    { label: '分析当前长势', prompt: '请结合当前田块的真实数据分析长势，并说明需要关注的问题。', icon: Leaf },
    { label: '检查数据准备', prompt: '请检查当前田块可用数据能支持哪些分析，并明确任何尚未满足的条件。', icon: Database },
    { label: '查看最近成果', prompt: '请检查当前田块是否已有可复用的真实成果；如有，请解释为什么可以复用。', icon: ChartNoAxesCombined },
  ]
})
</script>

<style scoped>
.workbench-home { display: grid; min-height: calc(100dvh - var(--v2-space-16)); padding: var(--v2-space-8) var(--v2-space-6) var(--v2-space-12); place-items: center; width: 100%; }
.workbench-home__stage { display: grid; gap: var(--v2-space-6); margin: 0 auto; max-width: var(--v2-assistant-reading); width: 100%; }
.workbench-home__hero { align-items: center; display: grid; gap: var(--v2-space-3); justify-items: center; text-align: center; }
.workbench-home__ai-mark { align-items: center; background: var(--v2-color-brand-primary); border: 4px solid var(--v2-color-bg-surface); border-radius: var(--v2-radius-overlay); box-shadow: 0 0 0 6px var(--v2-color-ai-soft), var(--v2-shadow-raised); color: var(--v2-color-text-on-brand); display: inline-flex; height: var(--v2-space-12); justify-content: center; margin-bottom: var(--v2-space-1); width: var(--v2-space-12); }
.workbench-home__hero h1 { color: var(--v2-color-text-primary); font: 600 28px/36px var(--v2-font-family-sans); letter-spacing: -.02em; margin: 0; }
.workbench-home__hero > p { color: var(--v2-color-text-secondary); font: var(--v2-type-body-large); margin: 0; }
.workbench-home__context { align-items: center; background: transparent; border: 0; border-radius: var(--v2-radius-pill); color: var(--v2-color-text-secondary); display: inline-flex; font: var(--v2-type-label); gap: var(--v2-space-2); justify-self: center; min-height: var(--v2-control-md); max-width: 100%; padding: 0 var(--v2-space-3); }
.workbench-home__context span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.workbench-home__context:hover { background: var(--v2-color-brand-pale); color: var(--v2-color-brand-active); }
.workbench-home__context:focus-visible, .workbench-home__goals button:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.workbench-home__composer { margin: 0 auto; max-width: var(--v2-assistant-composer); width: 100%; }
.workbench-home__composer :deep(.assistant-composer) { background: transparent; padding: 0; position: static; }
.workbench-home__composer :deep(.assistant-composer__inner) { max-width: none; }
.workbench-home__goals { display: grid; gap: var(--v2-space-3); margin: 0 auto; max-width: var(--v2-assistant-composer); width: 100%; }
.workbench-home__goals h2 { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); margin: 0; text-align: center; }
.workbench-home__goals > div { display: grid; gap: var(--v2-space-2); grid-template-columns: repeat(3, minmax(0, 1fr)); }
.workbench-home__goals button { align-items: center; background: var(--v2-color-bg-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: grid; font: var(--v2-type-label); gap: var(--v2-space-2); grid-template-columns: auto minmax(0, 1fr) auto; min-height: var(--v2-control-lg); padding: var(--v2-space-2) var(--v2-space-3); text-align: left; }
.workbench-home__goals button:hover { border-color: var(--v2-color-brand-primary); color: var(--v2-color-brand-active); }
.workbench-home__goals button span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }

@media (max-width: 767px) {
  .workbench-home { min-height: auto; padding: var(--v2-space-8) var(--v2-space-4) var(--v2-space-10); place-items: start center; }
  .workbench-home__stage { gap: var(--v2-space-5); }
  .workbench-home__hero h1 { font: var(--v2-type-page-title); }
  .workbench-home__hero > p { font: var(--v2-type-body); }
  .workbench-home__goals > div { grid-template-columns: 1fr; }
}
</style>
