<template>
  <AppPageLayout class="admin-governance" width="fluid">
    <template #header><AppPageHeader variant="admin" title="知识与来源" description="查看当前组织内已授权资料的来源与依据覆盖。"><template #status><AppStatus state="neutral">只读</AppStatus></template></AppPageHeader></template>
    <form class="admin-governance__search" role="search" @submit.prevent="applySearch"><AppInput v-model="query" label="搜索来源" placeholder="搜索来源"><template #leading><Search :size="18" /></template></AppInput></form>
    <AppAlert v-if="error" tone="error" title="来源暂时不可用">当前已确认的来源暂时无法加载，请稍后返回查看。</AppAlert>
    <section v-else class="admin-governance__ledger" aria-labelledby="governance-ledger-title">
      <header><h2 id="governance-ledger-title">来源</h2><span>{{ filtered.length }} 个当前来源</span></header>
      <div v-if="loading" class="admin-governance__loading"><AppSkeleton v-for="index in 3" :key="index" height="64px" /></div>
      <AppEmptyState v-else-if="!filtered.length" title="没有可展示来源" description="当前范围内没有可阅读的资料来源。"><template #icon><BookOpenCheck :size="22" /></template></AppEmptyState>
      <ol v-else><li v-for="source in filtered" :key="source.id"><button type="button" @click="openDetail(source)"><span class="admin-governance__source"><strong>{{ source.title }}</strong><small>{{ source.documentType }}</small></span><AppStatus :state="sourceEvidence(source).capability === 'PAGE_LEVEL' ? 'data' : 'neutral'">{{ sourceEvidence(source).capability === 'PAGE_LEVEL' ? '页级依据可用' : '来源级资料' }}</AppStatus><span class="admin-governance__page">{{ sourceEvidence(source).capability === 'PAGE_LEVEL' ? pageLabel(sourceEvidence(source)) : '暂无可信页码' }}</span><ChevronRight :size="18" aria-hidden="true" /></button></li></ol>
    </section>
    <AppDrawer :open="Boolean(selected)" title="来源详情" @close="selected = null"><article v-if="selected" class="admin-governance__detail"><span>来源详情</span><h2>{{ selected.title }}</h2><p>{{ sourceEvidence(selected).capability === 'PAGE_LEVEL' ? `当前来源存在可信${pageLabel(sourceEvidence(selected))}的依据范围。` : '当前来源只支持来源级说明，不提供可信页码。' }}</p><dl><div v-for="item in sourceMetadata(selected)" :key="item.label"><dt>{{ item.label }}</dt><dd>{{ item.value }}</dd></div></dl><AppButton variant="secondary" @click="openKnowledge(selected)">查看来源</AppButton></article></AppDrawer>
  </AppPageLayout>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { BookOpenCheck, ChevronRight, Search } from '@lucide/vue'
import { AppAlert, AppButton, AppDrawer, AppEmptyState, AppInput, AppPageHeader, AppSkeleton, AppStatus } from '@/design'
import type { EvidenceForUser } from '@/domain/evidence'
import type { KnowledgeDocumentForUser } from '@/domain/knowledge'
import { useKnowledgeWorkspace } from '@/presentation/composables/useKnowledgeWorkspace'
import AppPageLayout from '@/presentation/layouts/AppPageLayout.vue'
import { ROUTE_NAMES } from '@/router/routeNames'
const workspace = useKnowledgeWorkspace(); const router = useRouter(); const query = ref(''); const appliedQuery = ref(''); const selected = ref<KnowledgeDocumentForUser | null>(null)
const loading = computed(() => workspace.loadingDocuments.value); const error = computed(() => Boolean(workspace.error.value)); const filtered = computed(() => { const needle = appliedQuery.value.trim().toLocaleLowerCase('zh-CN'); return !needle ? workspace.documents.value : workspace.documents.value.filter(item => `${item.title} ${item.documentType} ${item.publisher ?? ''}`.toLocaleLowerCase('zh-CN').includes(needle)) })
const emptyEvidence: EvidenceForUser = { sourceTitle: '', sectionPath: '', excerpt: '', capability: 'SOURCE_LEVEL_ONLY', trustedPageStart: null, trustedPageEnd: null, supportsCitation: false, citationLabel: null, documentAccessReference: null, technicalDetail: {} }
function sourceEvidence(source: KnowledgeDocumentForUser) { return workspace.activeReading.value?.id === source.id ? workspace.activeReading.value.evidence : emptyEvidence }
function pageLabel(item: EvidenceForUser) { const end = item.trustedPageEnd !== null && item.trustedPageEnd !== item.trustedPageStart ? `–${item.trustedPageEnd}` : ''; return `第 ${item.trustedPageStart}${end} 页` }
function sourceMetadata(source: KnowledgeDocumentForUser) { return [{ label: '资料类型', value: source.documentType }, source.publisher ? { label: '发布机构', value: source.publisher } : null, source.authors ? { label: '作者', value: source.authors } : null, source.year ? { label: '年份', value: String(source.year) } : null].filter((item): item is { label: string; value: string } => Boolean(item)) }
function applySearch() { appliedQuery.value = query.value }
function openDetail(source: KnowledgeDocumentForUser) { workspace.selectDocument(source); selected.value = source }
async function openKnowledge(source: KnowledgeDocumentForUser) { workspace.selectDocument(source); selected.value = null; await router.push({ name: ROUTE_NAMES.knowledge, query: { origin: 'evidence' } }) }
onMounted(() => { void workspace.loadDocuments() })
</script>

<style scoped>
.admin-governance { overflow-x: clip; }.admin-governance__search { margin-bottom: var(--v2-space-4); max-width: var(--v2-content-prose); }.admin-governance__ledger { background: var(--v2-color-group-surface); border: var(--v2-border-subtle); border-radius: var(--v2-radius-surface); overflow: hidden; }.admin-governance__ledger > header { align-items: center; border-bottom: var(--v2-divider); display: flex; justify-content: space-between; padding: var(--v2-space-4) var(--v2-space-5); }.admin-governance__ledger h2 { font: var(--v2-type-label); margin: 0; }.admin-governance__ledger > header span { color: var(--v2-color-text-tertiary); font: var(--v2-type-caption); }.admin-governance__ledger ol { list-style: none; margin: 0; padding: 0; }.admin-governance__ledger li + li { border-top: var(--v2-divider); }.admin-governance__ledger button { align-items: center; background: transparent; border: 0; color: var(--v2-color-text-primary); cursor: pointer; display: grid; gap: var(--v2-space-4); grid-template-columns: minmax(0, 1.4fr) minmax(120px, .55fr) minmax(120px, .42fr) auto; padding: var(--v2-space-4) var(--v2-space-5); text-align: left; width: 100%; }.admin-governance__ledger button:hover { background: var(--v2-color-selected-surface); }.admin-governance__ledger button:focus-visible { outline: var(--app-focus-outline); outline-offset: calc(var(--v2-focus-offset) * -1); }.admin-governance__source { display: grid; gap: var(--v2-space-1); min-width: 0; }.admin-governance__source strong, .admin-governance__source small { overflow-wrap: anywhere; }.admin-governance__source small, .admin-governance__page { color: var(--v2-color-text-secondary); font: var(--v2-type-caption); }.admin-governance__loading { display: grid; gap: var(--v2-space-3); padding: var(--v2-space-4); }.admin-governance__detail { display: grid; gap: var(--v2-space-4); }.admin-governance__detail > span { color: var(--v2-color-brand-active); font: var(--v2-type-caption); font-weight: 700; letter-spacing: .06em; text-transform: uppercase; }.admin-governance__detail h2 { font: var(--v2-type-section-title); margin: 0; }.admin-governance__detail > p { color: var(--v2-color-text-secondary); margin: 0; }.admin-governance__detail dl { border-block: var(--v2-divider); margin: 0; padding-block: var(--v2-space-2); }.admin-governance__detail dl > div { display: grid; gap: var(--v2-space-3); grid-template-columns: 112px minmax(0, 1fr); padding-block: var(--v2-space-2); }.admin-governance__detail dt { color: var(--v2-color-text-secondary); }.admin-governance__detail dd { margin: 0; overflow-wrap: anywhere; }
@media (max-width: 767px) { .admin-governance__ledger button { align-items: start; grid-template-columns: minmax(0, 1fr) auto; }.admin-governance__ledger button :deep(.app-status), .admin-governance__page { display: none; }.admin-governance__detail dl > div { gap: var(--v2-space-1); grid-template-columns: 1fr; } }
</style>
