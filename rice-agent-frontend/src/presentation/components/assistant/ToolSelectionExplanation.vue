<template>
  <section class="tool-selection" aria-labelledby="tool-selection-title">
    <span>{{ selection.ambiguousCandidates ? '需要你的选择' : '专业分析' }}</span>
    <h3 id="tool-selection-title">{{ selection.title }}</h3>
    <p>{{ selection.message }}</p>
    <div v-if="selection.choices?.length" class="tool-selection__choices" role="radiogroup" aria-label="选择分析方式">
      <button
        v-for="choice in selection.choices"
        :key="choice.toolKey"
        type="button"
        role="radio"
        :aria-checked="selectedTool === choice.toolKey"
        :class="{ 'tool-selection__choice--selected': selectedTool === choice.toolKey }"
        :disabled="!choice.available"
        @click="selectedTool = choice.toolKey"
      >
        <span class="tool-selection__radio" aria-hidden="true"><Check v-if="selectedTool === choice.toolKey" :size="13" /></span><span class="tool-selection__choice-copy"><strong>{{ choice.label }}</strong><small><span class="tool-selection__source-label">数据来源</span>{{ choice.dataLabel }}</small></span>
        <span v-if="selectedTool === choice.toolKey" class="tool-selection__selected-label">已选择</span>
      </button>
    </div>
    <AppButton v-if="selection.choices?.length" size="small" :disabled="!selectedTool" @click="continueWithSelection">继续</AppButton>
  </section>
</template>

<script setup lang="ts">
import { ref, watch } from 'vue'
import { Check } from '@lucide/vue'
import { AppButton } from '@/design'
import type { AssistantToolSelectionPresentation } from '@/domain/assistant'

const props = defineProps<{ selection: AssistantToolSelectionPresentation }>()
const emit = defineEmits<{ (event: 'choose', toolKey: string): void }>()
const selectedTool = ref('')
watch(() => props.selection, () => { selectedTool.value = '' })
function submitChoice(choice: { toolKey: string }) { emit('choose', choice.toolKey) }
function continueWithSelection() {
  const choice = props.selection.choices?.find(item => item.toolKey === selectedTool.value)
  if (choice) submitChoice(choice)
}
</script>

<style scoped>
.tool-selection { border-left: 3px solid var(--v2-color-data-primary); display: grid; gap: var(--v2-space-2); padding-left: var(--v2-space-4); }
.tool-selection > span { color: var(--v2-color-data-strong); font: var(--v2-type-caption); font-weight: 650; }
.tool-selection h3 { font: var(--v2-type-section-title); margin: 0; }
.tool-selection p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.tool-selection__choices { display: grid; gap: var(--v2-space-2); margin-top: var(--v2-space-1); }
.tool-selection__choices button { align-items: center; background: var(--v2-color-object-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-control); color: var(--v2-color-text-primary); display: flex; gap: var(--v2-space-3); justify-content: space-between; min-height: var(--v2-touch-target-min); padding: var(--v2-space-3); text-align: left; }
.tool-selection__choices button:hover:not(:disabled) { border-color: var(--v2-color-data-primary); }
.tool-selection__choices button:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--app-focus-offset); }
.tool-selection__choice--selected { background: var(--v2-color-selected-surface) !important; border-color: var(--v2-color-data-strong) !important; }
.tool-selection__choices span { display: grid; gap: var(--v2-space-1); }
.tool-selection__choices small { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
@media (max-width: 767px) { .tool-selection { padding-left: var(--v2-space-3); } }
</style>

<style scoped>
.tool-selection { background:linear-gradient(120deg,#e4f2ee,#eaf3f6); border:1px solid #c7ded9; border-left:3px solid #398f89; border-radius:9px; padding:18px; gap:9px; }.tool-selection > span { font-size:11px; letter-spacing:.05em; color:#427d73; }.tool-selection h3 { font-size:17px; }.tool-selection > p { font-size:13px; line-height:1.75; color:#52716f; }.tool-selection__choices { gap:9px; margin-top:7px; }.tool-selection__choices button { background:#fbfefd; border:1px solid #cbdedb; border-radius:8px; padding:16px 13px; justify-content:flex-start; gap:12px; transition:background 160ms; }.tool-selection__choices .tool-selection__radio { width:20px; height:20px; border:1px solid #adc8c0; border-radius:50%; flex:0 0 auto; display:flex; align-items:center; justify-content:center; background:white; }.tool-selection__choice--selected .tool-selection__radio { background:#248c7e; border-color:#248c7e; color:white; }.tool-selection__choice--selected { background:#e1f2e9!important; border-color:#59a492!important; box-shadow:inset 3px 0 0 #31937c; }.tool-selection__choice-copy { flex:1; min-width:0; }.tool-selection__choice-copy strong { font-size:14px; }.tool-selection__choice-copy small { font-size:12px; color:#5a7c74; line-height:1.65; }.tool-selection__choices .tool-selection__source-label { display:inline; font-size:10px; color:#839a94; margin-right:9px; }.tool-selection__selected-label { color:#31816d; font-size:11px; white-space:nowrap; }.tool-selection > :last-child { justify-self:end; min-width:112px; margin-top:5px; }
@media(max-width:767px){ .tool-selection { padding:15px 13px; }.tool-selection__choices button { padding:14px 11px; }.tool-selection__selected-label { display:none!important; } }
@media(prefers-reduced-motion:reduce){ .tool-selection__choices button { transition:none; } }
</style>
