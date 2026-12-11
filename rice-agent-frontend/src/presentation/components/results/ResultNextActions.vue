<template><section class="result-next-actions" aria-labelledby="result-next-actions-title"><h3 id="result-next-actions-title">下一步</h3><div><AppButton variant="secondary" @click="emit('ask-assistant')">{{ assistantLabel }}</AppButton><AppButton v-if="fieldAvailable" variant="ghost" @click="emit('open-field')">返回田块</AppButton></div></section></template>
<script setup lang="ts">
import { computed } from 'vue'
import { AppButton } from '@/design'
import type { ResultPresentationKind } from '@/domain/result'
const props = defineProps<{ kind: ResultPresentationKind; fieldAvailable?: boolean }>()
const emit = defineEmits<{ (event: 'ask-assistant'): void; (event: 'open-field'): void }>()
const assistantLabel = computed(() => props.kind === 'cultivation' ? '问 AI 当前管理重点' : props.kind === 'phenology' ? '问 AI 当前阶段重点' : props.kind === 'fertilizer' ? '解释这份处方' : '在智能助手中继续提问')
</script>
<style scoped>.result-next-actions { border-top: 1px solid var(--app-color-border); display: grid; gap: var(--app-space-3); padding-top: var(--app-space-6); }.result-next-actions h3 { font-size: var(--app-type-h3-size); margin: 0; }.result-next-actions > div { display: flex; flex-wrap: wrap; gap: var(--app-space-2); } @media (max-width: 767px) { .result-next-actions > div { align-items: stretch; flex-direction: column; } }</style>
