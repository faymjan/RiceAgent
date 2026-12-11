<template>
  <article class="asset-detail">
    <header>
      <span aria-hidden="true"><Satellite :size="24" /></span>
      <div><p>{{ asset.modality }}</p><h3>{{ asset.name }}</h3></div>
    </header>
    <AppAlert v-if="asset.blocker" :tone="asset.status === 'failed' ? 'error' : 'warning'" :title="asset.statusLabel">{{ asset.blocker }}</AppAlert>
    <dl>
      <div><dt>采集日期</dt><dd>{{ formattedDate }}</dd></div>
      <div><dt>所属农场</dt><dd>{{ asset.farmName || '范围信息未完整登记' }}</dd></div>
      <div><dt>所属田块</dt><dd>{{ asset.fieldName || '范围信息未完整登记' }}</dd></div>
      <div><dt>生产季</dt><dd>{{ asset.seasonName || '范围信息未完整登记' }}</dd></div>
      <div><dt>分析就绪</dt><dd><AppStatus :state="tone">{{ asset.statusLabel }}</AppStatus></dd></div>
    </dl>
    <details>
      <summary>高级信息</summary>
      <dl>
        <div><dt>文件类型</dt><dd>{{ asset.technical.fileType || '未登记' }}</dd></div>
        <div><dt>坐标参考</dt><dd>{{ asset.technical.crs || '未登记' }}</dd></div>
        <div><dt>质量状态</dt><dd>{{ asset.technical.qualityStatus || '未登记' }}</dd></div>
        <div><dt>分析状态</dt><dd>{{ asset.technical.analysisStatus || '未登记' }}</dd></div>
        <div><dt>来源确认</dt><dd>{{ asset.technical.provenanceStatus || '未登记' }}</dd></div>
      </dl>
    </details>
    <AppButton v-if="showFieldAction && asset.scopeVerified" variant="secondary" @click="$emit('open-field', asset.fieldId)">打开田块数据</AppButton>
  </article>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { Satellite } from '@lucide/vue'
import { AppAlert, AppButton, AppStatus } from '@/design'
import type { AssetPresentation } from '@/domain/asset'

const props = withDefaults(defineProps<{ asset: AssetPresentation; showFieldAction?: boolean }>(), { showFieldAction: true })
defineEmits<{ (event: 'open-field', fieldId: string): void }>()
const formattedDate = computed(() => props.asset.captureDate ? new Date(props.asset.captureDate).toLocaleDateString('zh-CN') : '未登记')
const tone = computed(() => ({
  ready: 'success', working: 'primary', complete: 'success', needs_attention: 'warning', unavailable: 'warning', failed: 'error',
} as const)[props.asset.status])
</script>

<style scoped>
.asset-detail { display: grid; gap: var(--v2-space-6); }
.asset-detail > header { align-items: flex-start; display: flex; gap: var(--v2-space-3); }
.asset-detail > header > span { align-items: center; background: var(--v2-color-bg-surface-secondary); border-radius: var(--v2-radius-control); color: var(--v2-color-text-secondary); display: inline-flex; height: var(--v2-control-lg); justify-content: center; width: var(--v2-control-lg); }
.asset-detail header div { display: grid; gap: var(--v2-space-1); }
.asset-detail h3 { font: var(--v2-type-section-title); margin: 0; }
.asset-detail header p { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); margin: 0; }
.asset-detail dl { display: grid; margin: 0; }
.asset-detail dl > div { align-items: baseline; border-bottom: var(--v2-divider); display: grid; gap: var(--v2-space-4); grid-template-columns: minmax(88px, auto) 1fr; padding: var(--v2-space-3) 0; }
.asset-detail dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.asset-detail dd { color: var(--v2-color-text-primary); font: var(--v2-type-label); margin: 0; text-align: right; word-break: break-word; }
.asset-detail details { border-top: var(--v2-divider); padding-top: var(--v2-space-4); }
.asset-detail summary { color: var(--v2-color-text-secondary); cursor: pointer; font: var(--v2-type-label); }
.asset-detail summary:focus-visible { box-shadow: var(--app-focus-ring); outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
</style>
