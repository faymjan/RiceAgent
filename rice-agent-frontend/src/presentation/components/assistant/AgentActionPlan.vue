<template>
  <section v-if="plan.visible" class="agent-action-plan" aria-labelledby="agent-plan-title">
    <header>
      <span><ListChecks :size="17" aria-hidden="true" /></span>
      <div><h3 id="agent-plan-title">{{ plan.title }}</h3><p>{{ complete ? '处理步骤已完成' : '以下是本次处理会核对的内容' }}</p></div>
      <button v-if="complete" type="button" :aria-expanded="expanded" @click="expanded = !expanded">{{ expanded ? '收起' : '展开' }}</button>
    </header>
    <ol v-if="expanded">
      <li v-for="step in plan.steps.slice(0, 5)" :key="step.id" :class="`agent-action-plan__step--${step.status}`">
        <CheckCircle2 v-if="step.status === 'complete'" :size="16" aria-hidden="true" />
        <CircleDot v-else-if="step.status === 'current'" :size="16" aria-hidden="true" />
        <Circle v-else :size="16" aria-hidden="true" />
        {{ step.label }}
      </li>
    </ol>
  </section>
</template>

<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { CheckCircle2, Circle, CircleDot, ListChecks } from '@lucide/vue'
import type { AgentActionPlanPresentation } from '@/domain/assistant'

const props = defineProps<{ plan: AgentActionPlanPresentation }>()
const complete = computed(() => props.plan.steps.length > 0 && props.plan.steps.every(step => step.status === 'complete'))
const expanded = ref(!complete.value)
watch(complete, value => { expanded.value = !value })
</script>

<style scoped>
.agent-action-plan { background: var(--v2-color-ai-soft); border-left: 3px solid var(--v2-color-ai-accent); display: grid; gap: var(--v2-space-3); margin-top: var(--v2-space-4); padding: var(--v2-space-3) var(--v2-space-4); }
.agent-action-plan header { align-items: center; display: flex; gap: var(--v2-space-3); }
.agent-action-plan header > span { align-items: center; color: var(--v2-color-ai-accent); display: inline-flex; }
.agent-action-plan header > div { display: grid; flex: 1; gap: var(--v2-space-1); }
.agent-action-plan h3 { font: var(--v2-type-label); margin: 0; }
.agent-action-plan p { color: var(--v2-color-text-secondary); font: var(--v2-type-caption); margin: 0; }
.agent-action-plan header button { background: transparent; border: 0; border-radius: var(--v2-radius-control); color: var(--v2-color-ai-accent); font: var(--v2-type-label); min-height: var(--v2-control-sm); padding: 0 var(--v2-space-2); }
.agent-action-plan header button:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.agent-action-plan ol { display: grid; gap: var(--v2-space-2); list-style: none; margin: 0; padding: 0; }
.agent-action-plan li { align-items: center; color: var(--v2-color-text-secondary); display: flex; font: var(--v2-type-body); gap: var(--v2-space-2); }
.agent-action-plan__step--current { color: var(--v2-color-ai-accent) !important; font-weight: 600; }
.agent-action-plan__step--next { color: var(--v2-color-text-tertiary) !important; }
</style>
