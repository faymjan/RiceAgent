<template>
  <aside class="field-ai-sidecar" aria-labelledby="field-ai-sidecar-title">
    <header><span aria-hidden="true"><Sparkles :size="19" /></span><div><h2 id="field-ai-sidecar-title">继续与 AI 协作</h2><p>智能助手会带入当前已确认的田块和生产季，不会猜测缺失数据。</p></div></header>
    <dl>
      <div><dt>当前田块</dt><dd>{{ fieldName }}</dd></div>
      <div><dt>已登记数据</dt><dd>{{ assetCount }} 项</dd></div>
      <div><dt>可读成果</dt><dd>{{ resultCount }} 项</dd></div>
    </dl>
    <div class="field-ai-sidecar__actions">
      <AppButton @click="emit('open-assistant')">打开智能助手</AppButton>
      <AppButton variant="secondary" @click="emit('close')">留在田块</AppButton>
    </div>
  </aside>
</template>

<script setup lang="ts">
import { Sparkles } from '@lucide/vue'
import { AppButton } from '@/design'

defineProps<{ fieldName: string; assetCount: number; resultCount: number }>()
const emit = defineEmits<{ (event: 'open-assistant'): void; (event: 'close'): void }>()
</script>

<style scoped>
.field-ai-sidecar { display: grid; gap: var(--v2-space-6); }
.field-ai-sidecar > header { align-items: flex-start; display: flex; gap: var(--v2-space-3); }
.field-ai-sidecar > header > span { align-items: center; background: var(--v2-color-ai-soft); border-radius: var(--v2-radius-control); color: var(--v2-color-ai-accent); display: inline-flex; height: var(--v2-control-md); justify-content: center; width: var(--v2-control-md); }
.field-ai-sidecar h2 { font: var(--v2-type-section-title); margin: 0; }
.field-ai-sidecar p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); line-height: var(--v2-type-body-line-height); margin: var(--v2-space-1) 0 0; }
.field-ai-sidecar dl { display: grid; margin: 0; }
.field-ai-sidecar dl > div { align-items: baseline; border-bottom: var(--v2-divider); display: flex; justify-content: space-between; padding: var(--v2-space-3) 0; }
.field-ai-sidecar dt { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }
.field-ai-sidecar dd { font: var(--v2-type-label); margin: 0; text-align: right; }
.field-ai-sidecar__actions { display: grid; gap: var(--v2-space-3); }
</style>
