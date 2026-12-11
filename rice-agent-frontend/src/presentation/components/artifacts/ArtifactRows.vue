<template>
  <ul class="artifact-rows">
    <li v-for="file in items" :key="file.id || file.name">
      <FileDown :size="19" aria-hidden="true" />
      <div><strong>{{ file.name }}</strong><p>{{ fileTypeLabel(file.fileType) }}<template v-if="file.sizeBytes"> · {{ fileSize(file.sizeBytes) }}</template></p></div>
      <AppButton v-if="file.downloadable && file.downloadUrl" size="small" variant="secondary" :aria-label="`下载 ${file.name}`" @click="emit('download', file)"><template #leading><Download :size="15" /></template>下载</AppButton>
      <AppStatus v-else state="warning">暂不可下载</AppStatus>
    </li>
  </ul>
</template>

<script setup lang="ts">
import { Download, FileDown } from '@lucide/vue'
import { AppButton, AppStatus } from '@/design'
import type { ArtifactForUser } from '@/domain/artifact'
defineProps<{ items: ArtifactForUser[] }>()
const emit = defineEmits<{ (event: 'download', artifact: ArtifactForUser): void }>()
function fileSize(value: number) { if (value < 1024) return `${value} B`; if (value < 1024 * 1024) return `${(value / 1024).toFixed(1)} KB`; return `${(value / 1024 / 1024).toFixed(1)} MB` }
function fileTypeLabel(value?: string) { return value ? value.toUpperCase() : '文件类型未登记' }
</script>

<style scoped>
.artifact-rows { list-style: none; margin: 0; padding: 0; }
.artifact-rows li { align-items: center; display: flex; gap: var(--v2-space-3); padding-block: var(--v2-space-3); }
.artifact-rows li + li { border-top: var(--v2-divider); }
.artifact-rows li > svg { color: var(--v2-color-brand-primary); flex: 0 0 auto; }
.artifact-rows li > div { display: grid; flex: 1; gap: var(--v2-space-1); min-width: 0; }
.artifact-rows strong { overflow-wrap: anywhere; }.artifact-rows p { color: var(--v2-color-text-secondary); font: var(--v2-type-caption); margin: 0; }
@media (max-width: 767px) { .artifact-rows li { align-items: flex-start; flex-wrap: wrap; }.artifact-rows li > div { flex-basis: calc(100% - var(--v2-space-8)); } }
</style>
