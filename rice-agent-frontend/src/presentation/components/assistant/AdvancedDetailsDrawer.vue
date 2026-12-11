<template>
  <AppDrawer :open="open" title="高级详情" @close="emit('close')">
    <div class="advanced-details">
      <AppAlert tone="info" title="技术信息">这些信息用于诊断和追溯，不改变当前权限、数据范围或结果可信边界。</AppAlert>
      <dl>
        <div v-for="(item, index) in items" :key="`${item.label}-${index}`">
          <dt>{{ item.label }}</dt><dd>{{ item.value }}</dd>
        </div>
      </dl>
      <AppEmptyState v-if="!items.length" title="没有额外技术信息" />
    </div>
  </AppDrawer>
</template>

<script setup lang="ts">
import { AppAlert, AppDrawer, AppEmptyState } from '@/design'
import type { AssistantTechnicalItem } from '@/domain/assistant'
withDefaults(defineProps<{ open: boolean; items?: AssistantTechnicalItem[] }>(), { items: () => [] })
const emit = defineEmits<{ (event: 'close'): void }>()
</script>

<style scoped>
.advanced-details { display: grid; gap: var(--app-space-6); }
.advanced-details dl { display: grid; gap: var(--app-space-2); margin: 0; }
.advanced-details dl > div { border-bottom: 1px solid var(--app-color-border); display: grid; gap: var(--app-space-1); padding: var(--app-space-3) 0; }
.advanced-details dt { color: var(--app-color-text-muted); font-size: var(--app-type-caption-size); }
.advanced-details dd { color: var(--app-color-text-primary); font-family: var(--app-font-family); line-height: var(--app-type-body-line-height); margin: 0; overflow-wrap: anywhere; }
</style>
