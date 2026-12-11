<template>
  <section class="asset-selector" :class="{ 'asset-selector--compact-status': compactStatus }" aria-labelledby="input-data-title">
    <fieldset><legend id="input-data-title">输入数据</legend><p>仅使用资产自身登记信息，不合并其他数据集的波段、时间、坐标或来源。</p>
      <AppEmptyState v-if="!assets.length" title="缺少可用于分析的数据" description="当前授权范围没有匹配这项工具模态的已登记影像。" />
      <template v-else><AppSelect :model-value="selectedId" label="影像数据" placeholder="选择已登记影像" :options="options" required @update:model-value="emit('select', String($event))" />
        <slot v-if="selected" name="selected-status" :selected="selected"><div class="asset-selector__status" :class="{ 'asset-selector__status--attention': !selected.eligible }"><span v-if="compactStatus" class="asset-selector__icon" aria-hidden="true"><FileImage :size="19" /></span><span class="asset-selector__copy"><strong>{{ selected.message }}</strong><span>{{ selected.name }} · {{ selected.sensorLabel }}</span><small v-if="!selected.eligible && selected.message === '需要确认波段信息'">当前无法可靠确认影像波段信息，因此不能执行分析。</small></span><span v-if="compactStatus" class="asset-selector__state">{{ selected.eligible ? '已登记' : '待确认' }}</span></div></slot>
      </template>
    </fieldset>
  </section>
</template>
<script setup lang="ts">
import { computed } from 'vue'
import { FileImage } from '@lucide/vue'
import { AppEmptyState, AppSelect } from '@/design'
import type { ExpertAssetPresentation } from '@/domain/expert'
const props = withDefaults(defineProps<{ assets: ExpertAssetPresentation[]; selectedId: string; compactStatus?: boolean }>(), { compactStatus: false })
const emit = defineEmits<{ (event: 'select', value: string): void }>()
const selected = computed(() => props.assets.find(item => item.id === props.selectedId))
const options = computed(() => props.assets.map(item => ({ label: `${item.name} · ${item.message}`, value: item.id })))
</script>
<style scoped>
.asset-selector fieldset { border: 0; margin: 0; padding: 0; }.asset-selector legend { font: var(--v2-type-section-heading); }.asset-selector p { color: var(--app-color-text-secondary); margin: var(--app-space-1) 0 var(--app-space-4); }
.asset-selector__status { background: var(--v2-color-state-success-soft); border: var(--v2-border-subtle); border-left: 4px solid var(--app-color-success); border-radius: var(--v2-radius-control); display: grid; gap: var(--app-space-1); margin-top: var(--app-space-4); padding: var(--v2-space-3) var(--v2-space-4); }.asset-selector__status--attention { background: var(--v2-color-state-warning-soft); border-left-color: var(--app-color-warning); }.asset-selector__status span, .asset-selector__status small { color: var(--app-color-text-secondary); }
.asset-selector__copy { display: grid; gap: 2px; min-width: 0; }.asset-selector__copy strong { color: var(--v2-professional-heading); font-size: 13px; }.asset-selector__copy > span { font-size: 13px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.asset-selector--compact-status .asset-selector__status { align-items: center; background: var(--v2-professional-surface); border: 1px solid var(--v2-professional-divider); border-radius: var(--v2-radius-control); box-shadow: inset 2px 0 0 var(--v2-color-field-primary); gap: 11px; grid-template-columns: auto minmax(0, 1fr) auto; margin-top: 9px; padding: 9px 11px; }.asset-selector--compact-status .asset-selector__status--attention { background: var(--v2-professional-attention-soft); border-color: var(--v2-color-border-strong); box-shadow: inset 2px 0 0 var(--v2-professional-attention); }
.asset-selector__icon { align-items: center; background: var(--v2-professional-ready-soft); border-radius: 7px; color: var(--v2-professional-ready); display: inline-flex; height: 34px; justify-content: center; width: 34px; }.asset-selector__state { background: var(--v2-professional-ready-soft); border: 1px solid var(--v2-color-border-subtle); border-radius: var(--v2-radius-pill); color: var(--v2-professional-ready) !important; font-size: 11px; font-weight: 700; line-height: 22px; padding: 0 8px; }.asset-selector__status--attention .asset-selector__state { background: var(--v2-professional-attention-soft); border-color: var(--v2-color-border-strong); color: var(--v2-professional-attention) !important; }
@media (max-width: 520px) {
  .asset-selector--compact-status .asset-selector__status { align-items: start; grid-template-columns: auto minmax(0, 1fr); padding: 10px; }
  .asset-selector__copy > span { white-space: normal; }
  .asset-selector__state { grid-column: 2; justify-self: start; }
}
</style>
