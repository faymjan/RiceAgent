<template>
  <div class="artifact-panel">
    <template v-for="group in visibleGroups" :key="group.id">
      <details v-if="group.id === 'technical'" class="artifact-panel__technical">
        <summary>{{ group.label }}（{{ group.items.length }}）</summary>
        <ArtifactRows :items="group.items" @download="emit('download', $event)" />
      </details>
      <section v-else :aria-labelledby="`artifact-group-${group.id}`">
        <header><div><h2 :id="`artifact-group-${group.id}`">{{ group.label }}</h2><p>{{ group.description }}</p></div><component :is="group.icon" :size="20" aria-hidden="true" /></header>
        <AppAlert v-if="group.id === 'gis'" tone="info" title="空间文件仅提供受控下载">存在 GIS 文件不代表当前网页能够安全渲染地图；地图、坐标系与图例将在独立 GIS 阶段核验。</AppAlert>
        <ArtifactRows :items="group.items" @download="emit('download', $event)" />
      </section>
    </template>
  </div>
</template>

<script setup lang="ts">
import { computed } from 'vue'
import { FileArchive, FileImage, FileJson, Map } from '@lucide/vue'
import { AppAlert } from '@/design'
import type { ArtifactForUser, ArtifactPresentationGroup } from '@/domain/artifact'
import ArtifactRows from './ArtifactRows.vue'
const props = defineProps<{ artifacts: ArtifactForUser[] }>()
const emit = defineEmits<{ (event: 'download', artifact: ArtifactForUser): void }>()
const metadata: Array<{ id: ArtifactPresentationGroup; label: string; description: string; icon: typeof FileArchive }> = [
  { id: 'recommended', label: 'Recommended', description: '优先交付给用户的真实文件。', icon: FileArchive },
  { id: 'preview', label: 'Preview', description: '仅在文件登记为预览时展示，不冒充原始成果。', icon: FileImage },
  { id: 'gis', label: 'GIS', description: '可下载的空间文件；当前不启用地图渲染。', icon: Map },
  { id: 'technical', label: 'Technical', description: '用于专业审计和排障的技术文件。', icon: FileJson },
]
const visibleGroups = computed(() => metadata.map(group => ({ ...group, items: props.artifacts.filter(item => item.group === group.id) })).filter(group => group.items.length))
</script>

<style scoped>
.artifact-panel, .artifact-panel section { display: grid; gap: var(--v2-space-4); }
.artifact-panel { gap: var(--v2-space-8); }
.artifact-panel section > header { align-items: flex-start; display: flex; gap: var(--v2-space-4); justify-content: space-between; }
.artifact-panel section > header > div { display: grid; gap: var(--v2-space-1); }
.artifact-panel h2 { font: var(--v2-type-section-title); margin: 0; }
.artifact-panel header p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.artifact-panel header svg { color: var(--v2-color-text-tertiary); }
.artifact-panel__technical { border-top: var(--v2-divider); padding-top: var(--v2-space-4); }
.artifact-panel__technical summary { cursor: pointer; font: var(--v2-type-label); }
.artifact-panel__technical summary:focus-visible { outline: var(--app-focus-outline); outline-offset: var(--v2-focus-offset); }
.artifact-panel__technical :deep(.artifact-rows) { margin-top: var(--v2-space-3); }
</style>
