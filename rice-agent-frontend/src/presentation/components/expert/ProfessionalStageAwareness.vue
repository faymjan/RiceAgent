<template>
  <ol class="professional-stage-awareness" :aria-label="ariaLabel">
    <li v-for="stage in stages" :key="stage.id" :class="{ 'is-complete': stage.complete, 'is-current': stage.current }">
      <button type="button" :aria-current="stage.current ? 'step' : undefined" :aria-label="`${stage.index} ${stage.label}，${stage.complete ? '已完成' : stage.current ? '当前步骤' : '待完成'}`" @click="emit('navigate', stage.target)">
        <span class="professional-stage-awareness__index">{{ stage.index }}</span>
        <span>{{ stage.label }}</span>
        <Check v-if="stage.complete" :size="14" aria-hidden="true" />
        <span v-else-if="stage.current" class="professional-stage-awareness__current">当前</span>
      </button>
    </li>
  </ol>
</template>

<script setup lang="ts">
import { Check } from '@lucide/vue'

export interface ProfessionalStage {
  id: string
  index: string
  label: string
  target: string
  complete: boolean
  current: boolean
}

withDefaults(defineProps<{ stages: ProfessionalStage[]; ariaLabel?: string }>(), { ariaLabel: '工作流进度' })
const emit = defineEmits<{ (event: 'navigate', target: string): void }>()
</script>

<style scoped>
.professional-stage-awareness { align-items: stretch; border-bottom: 1px solid var(--v2-professional-divider); display: flex; gap: 2px; list-style: none; margin: 0; padding: 0 2px; }
.professional-stage-awareness li { display: flex; }
.professional-stage-awareness button { align-items: center; background: transparent; border: 0; border-bottom: 2px solid transparent; color: var(--v2-professional-text-muted); cursor: pointer; display: inline-flex; font: 620 12px/18px var(--v2-font-family-sans); gap: 6px; min-height: 36px; padding: 0 12px; }
.professional-stage-awareness button:hover { background: var(--v2-professional-execution-surface); color: var(--v2-professional-identity); }
.professional-stage-awareness button:focus-visible { outline: 3px solid var(--app-color-focus-ring); outline-offset: -2px; }
.professional-stage-awareness li.is-current button { border-bottom-color: var(--v2-professional-accent); color: var(--v2-professional-identity-strong); }
.professional-stage-awareness li.is-complete svg { color: var(--v2-professional-ready-indicator); }
.professional-stage-awareness__index { color: var(--v2-professional-index-muted); font: 700 11px/1 var(--v2-font-family-mono); }
.is-current .professional-stage-awareness__index { color: var(--v2-professional-accent); }
.professional-stage-awareness__current { background: var(--v2-professional-accent-soft); border-radius: var(--v2-radius-pill); color: var(--v2-professional-identity); font-size: 10px; line-height: 18px; padding: 0 6px; }
@media (max-width: 768px) {
  .professional-stage-awareness { overflow-x: auto; scrollbar-width: thin; }
  .professional-stage-awareness li { flex: 1 0 auto; }
  .professional-stage-awareness button { justify-content: center; min-height: var(--v2-touch-target-min); padding-inline: 10px; width: 100%; }
}
@media (max-width: 520px) {
  .professional-stage-awareness { padding-inline: 0; }
  .professional-stage-awareness button { gap: 4px; padding-inline: 7px; }
  .professional-stage-awareness__current { padding-inline: 5px; }
}
</style>
