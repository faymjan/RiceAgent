<template>
  <div class="evidence-panel">
    <section v-if="dataSources.length" aria-labelledby="used-data-title">
      <header><h2 id="used-data-title">使用的数据</h2><p>只显示当前已授权成果登记的输入摘要。</p></header>
      <dl class="evidence-panel__sources">
        <div v-for="item in dataSources" :key="`${item.label}:${item.detail}`"><dt>{{ item.label }}</dt><dd>{{ item.detail }}</dd></div>
      </dl>
    </section>

    <section aria-labelledby="knowledge-evidence-title">
      <header><h2 id="knowledge-evidence-title">依据</h2><p>算法成果与知识依据分别呈现。</p></header>
      <AppEmptyState v-if="!evidence.length" title="暂无登记依据" description="当前结果没有返回可核验的知识来源，因此不会补造引用或页码。"><template #icon><BookOpenCheck :size="23" /></template></AppEmptyState>
      <EvidenceList v-else :evidence="evidence" />
      <AppButton v-if="evidence.length" size="small" variant="secondary" @click="emit('open-knowledge')">查找相关资料</AppButton>
    </section>
  </div>
</template>

<script setup lang="ts">
import { BookOpenCheck } from '@lucide/vue'
import { AppButton, AppEmptyState } from '@/design'
import type { EvidenceForUser } from '@/domain/evidence'
import type { ResultDataSourceForUser } from '@/domain/result'
import EvidenceList from './EvidenceList.vue'
defineProps<{ evidence: EvidenceForUser[]; dataSources: ResultDataSourceForUser[] }>()
const emit = defineEmits<{ (event: 'open-knowledge'): void }>()
</script>

<style scoped>
.evidence-panel, .evidence-panel section { display: grid; gap: var(--v2-space-4); }
.evidence-panel { gap: var(--v2-space-8); }
.evidence-panel header { display: grid; gap: var(--v2-space-1); }
.evidence-panel h2 { font: var(--v2-type-section-title); margin: 0; }
.evidence-panel header p, .evidence-panel p, .evidence-panel small { color: var(--v2-color-text-secondary); font: var(--v2-type-body); margin: 0; }
.evidence-panel__sources { margin: 0; }
.evidence-panel__sources > div { display: grid; gap: var(--v2-space-3); grid-template-columns: minmax(120px, .3fr) minmax(0, 1fr); padding-block: var(--v2-space-3); }
.evidence-panel__sources > div + div { border-top: var(--v2-divider); }
.evidence-panel dt { color: var(--v2-color-text-secondary); }.evidence-panel dd { margin: 0; }
@media (max-width: 767px) { .evidence-panel__sources > div { grid-template-columns: 1fr; } }
</style>
