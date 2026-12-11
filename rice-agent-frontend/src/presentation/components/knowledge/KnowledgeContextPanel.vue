<template>
  <div class="knowledge-context-panel">
    <header>
      <span>资料依据</span>
      <h2>依据</h2>
      <p>页码仅在后端已核验出处时显示。</p>
    </header>
    <template v-if="workspace.evidence.value.length">
      <EvidenceSummary :evidence="workspace.evidence.value" />
      <EvidenceList :evidence="workspace.evidence.value" />
    </template>
    <AppEmptyState v-else title="选择一条知识内容" description="搜索或浏览文档后，这里会显示对应的来源边界。"><template #icon><BookOpenCheck :size="22" /></template></AppEmptyState>
  </div>
</template>

<script setup lang="ts">
import { BookOpenCheck } from '@lucide/vue'
import { AppEmptyState } from '@/design'
import { useKnowledgeWorkspace } from '@/presentation/composables/useKnowledgeWorkspace'
import EvidenceList from '@/presentation/components/evidence/EvidenceList.vue'
import EvidenceSummary from '@/presentation/components/evidence/EvidenceSummary.vue'

const workspace = useKnowledgeWorkspace()
</script>

<style scoped>
.knowledge-context-panel { display: grid; gap: var(--v2-space-6); min-height: 100%; padding: var(--v2-space-6); }
.knowledge-context-panel > header { border-bottom: var(--v2-divider); display: grid; gap: var(--v2-space-1); padding-bottom: var(--v2-space-4); }
.knowledge-context-panel > header span { color: var(--v2-color-brand-active); font: var(--v2-type-caption); font-weight: 700; letter-spacing: .06em; text-transform: uppercase; }
.knowledge-context-panel h2 { font: var(--v2-type-section-title); margin: 0; }
.knowledge-context-panel header p { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
</style>
