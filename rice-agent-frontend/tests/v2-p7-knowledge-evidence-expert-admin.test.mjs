import assert from 'node:assert/strict'
import { access, readFile } from 'node:fs/promises'
import test, { after } from 'node:test'
import { createServer } from 'vite'

const read = path => readFile(path, 'utf8')
const paths = {
  routes: 'src/router/routes.ts', names: 'src/router/routeNames.ts', navigation: 'src/presentation/navigation/navigationModel.ts', sidebar: 'src/presentation/navigation/GlobalSidebar.vue',
  knowledgePage: 'src/presentation/pages/knowledge/KnowledgePage.vue', knowledgeContext: 'src/presentation/components/knowledge/KnowledgeContextPanel.vue', knowledgeApi: 'src/api/knowledge.ts', knowledgeState: 'src/presentation/composables/useKnowledgeWorkspace.ts',
  evidenceItem: 'src/presentation/components/evidence/EvidenceItem.vue', evidenceList: 'src/presentation/components/evidence/EvidenceList.vue', evidencePanel: 'src/presentation/components/evidence/EvidencePanel.vue', evidenceDrawer: 'src/presentation/components/assistant/EvidenceDrawer.vue', resultEvidence: 'src/presentation/components/results/ResultEvidence.vue',
  expertMode: 'src/presentation/composables/useExpertMode.ts', expertPage: 'src/presentation/pages/expert/ProfessionalToolPage.vue', expertIndex: 'src/presentation/pages/expert/ExpertIndexPage.vue', admin: 'src/presentation/pages/admin/AdminGovernancePage.vue',
}
const source = Object.fromEntries(await Promise.all(Object.entries(paths).map(async ([key, path]) => [key, await read(path)])))
const productionTemplate = value => value.split('<script')[0]
const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const evidence = await vite.ssrLoadModule('/src/adapters/evidence.ts')
const knowledge = await vite.ssrLoadModule('/src/adapters/knowledge.ts')

test('1 Knowledge is a real authenticated product route with a named Evidence context', () => {
  assert.match(source.routes, /path: '\/knowledge'[\s\S]*KnowledgePage\.vue[\s\S]*context: knowledgeContext[\s\S]*requiresAuth: true[\s\S]*productArea: 'knowledge'/)
  assert.match(source.names, /knowledge: 'knowledge'/)
})

test('2 R0 primary navigation is exactly Assistant Farms Outcomes Professional Tools', async () => {
  const navigation = await vite.ssrLoadModule('/src/presentation/navigation/navigationModel.ts')
  assert.deepEqual(navigation.VISIBLE_PRIMARY_NAVIGATION.map(item => item.label), ['智能助手', '我的农田', '任务与成果', '专业工具'])
  assert.equal(navigation.VISIBLE_PRIMARY_NAVIGATION.length, 4)
})

test('3 Expert and Admin remain secondary instead of primary products', () => {
  assert.doesNotMatch(source.navigation, /key: ['"](?:expert|admin)/)
  assert.match(source.sidebar, /专业模式/)
  assert.match(source.sidebar, /<span>管理<\/span>/)
})

test('4 Knowledge consumes the existing authenticated list and search contracts', () => {
  assert.match(source.knowledgeApi, /get<KnowledgeDocumentListDto>\('\/api\/knowledge\/documents'/)
  assert.match(source.knowledgeApi, /post<[^>]+KnowledgeSearchResponseDto>\('\/api\/knowledge\/search'/)
  assert.doesNotMatch(source.knowledgeApi, /function\s+(?:upload|delete)|\{[^}]*org_id[^}]*\}/)
})

test('5 Knowledge request state rejects stale cross-account responses', () => {
  assert.match(source.knowledgeState, /currentUser\?\.id[\s\S]*currentOrg\?\.id/)
  assert.match(source.knowledgeState, /scope === currentScope\(\)[\s\S]*auth\.authStatus === 'authenticated'/)
  assert.match(source.knowledgeState, /\.abort\(\)/)
})

test('6 Knowledge UI contains no governance or vector-database surface', () => {
  assert.doesNotMatch(productionTemplate(source.knowledgePage + source.knowledgeContext), /Milvus|embedding|chunk id|向量分数|上传知识|删除知识|来源治理后台/i)
  assert.match(source.knowledgePage, /来源详情/)
})

test('7 search hit maps only a validated backend page range to PAGE_LEVEL', () => {
  const mapped = knowledge.mapKnowledgeSearchHit({ document_id: 'doc', document_version_id: 'v1', chunk_id: 'chunk', title: '资料', page_start: 8, page_end: 9, snippet: '内容', retrieval_score: .7, citation_label: '第8-9页', document_access_reference: '/api/knowledge/documents/doc/file', knowledge_status: 'AVAILABLE', version_number: 1 })
  assert.equal(mapped.evidence.capability, 'PAGE_LEVEL')
  assert.deepEqual([mapped.evidence.trustedPageStart, mapped.evidence.trustedPageEnd], [8, 9])
})

test('8 document browsing remains SOURCE_LEVEL_ONLY and never fabricates a page', () => {
  const mapped = knowledge.mapKnowledgeDocument({ document_id: 'doc', source_id: null, asset_id: null, original_file_name: 'a.pdf', title: '资料', document_type: 'TECHNICAL_GUIDE', crop: null, region: null, year: null, authors: null, publisher_or_organization: null, standard_number: null, language: 'zh-CN', knowledge_status: 'AVAILABLE', ingestion_status: 'SUCCESS', current_version_id: 'v1', page_count: 20, file_size: 10, version_number: 1, created_at: '', updated_at: '' })
  const reading = knowledge.readingFromDocument(mapped)
  assert.equal(mapped.documentType, '技术指南')
  assert.equal(reading.evidence.capability, 'SOURCE_LEVEL_ONLY')
  assert.equal(reading.evidence.trustedPageStart, null)
})

test('9 invalid PAGE_LEVEL provenance fails closed to source level', () => {
  for (const raw of [{ page_start: 0, page_end: 1 }, { page_start: 9, page_end: 4 }, { page_start: '8', page_end: 8 }]) {
    assert.equal(evidence.mapEvidenceForUser({ source_title: '资料', citation_capability: 'PAGE_LEVEL', ...raw }).capability, 'SOURCE_LEVEL_ONLY')
  }
})

test('10 shared Evidence item renders provenance with words and a keyboard target', () => {
  assert.match(source.evidenceItem, /来源级引用，无可信页码/)
  assert.match(source.evidenceItem, /tabindex="0"/)
  assert.match(source.evidenceItem, /aria-label="`打开来源/)
})

test('11 Assistant Result and Knowledge share EvidenceList semantics', () => {
  assert.match(source.evidenceDrawer, /components\/evidence\/EvidenceList\.vue/)
  assert.match(source.evidencePanel, /EvidenceList/)
  assert.match(source.knowledgePage, /EvidenceList/)
  assert.match(source.knowledgeContext, /EvidenceList/)
  assert.match(source.resultEvidence, /EvidencePanel/)
})

test('12 Result keeps algorithm input and knowledge evidence in separate sections', () => {
  assert.match(source.evidencePanel, /使用的数据/)
  assert.match(source.evidencePanel, /算法成果与知识依据分别呈现/)
})

test('13 Knowledge AI handoff uses scoped conversation draft instead of raw source payload in URL', () => {
  assert.match(source.knowledgePage, /conversation\.setDraft/)
  assert.doesNotMatch(source.knowledgePage, /query:\s*\{[^}]*document|chunk_id|source_id/)
})

test('14 Expert preference is scoped by authenticated user and org', () => {
  assert.match(source.expertMode, /currentUser\?\.id[\s\S]*currentOrg\?\.id/)
  assert.match(source.expertMode, /rice_agent_expert_mode_v2:/)
})

test('15 superseded-by-P5 contract removes legacy Expert-mode technical exposure from Professional Tools', () => {
  assert.equal((source.expertPage.match(/AdvancedParameters v-if="expertMode\.enabled\.value"/g) || []).length, 0)
  assert.doesNotMatch(source.expertPage, /useExpertMode|AdvancedParameters/)
})

test('16 superseded-by-P5 contract keeps one workflow authority without legacy Expert disclosure', () => {
  assert.doesNotMatch(source.expertPage, /不会跳过授权、资格检查或冻结的科学参数/)
  assert.match(source.expertPage, /const state = useExpertTool/)
  assert.equal((source.expertPage.match(/const state = useExpertTool/g) || []).length, 1)
})

test('17 superseded-by-P5 technical disclosure component is removed', async () => {
  assert.equal(await access('src/presentation/components/expert/AdvancedParameters.vue').then(() => true, () => false), false)
  assert.doesNotMatch(productionTemplate(source.expertPage), /algorithm key|registry key|raw task|checksum|storage path/i)
})

test('18 Expert implementation exposes no chain of thought', () => {
  assert.doesNotMatch(source.expertMode + source.expertPage + source.expertIndex, /chain.of.thought|思维链|reasoning trace/i)
})

test('19 M3M remains under the existing strict asset and eligibility gate', () => {
  assert.match(source.expertPage, /波段信息尚未得到可信确认，因此当前不能执行/)
  assert.doesNotMatch(source.expertPage, /强制继续|DJI默认波段|自动猜测/)
})

test('20 Admin route is capability gated and presents an honest unavailable boundary', () => {
  assert.match(source.routes, /path: '\/admin'[\s\S]*AdminGovernancePage\.vue[\s\S]*requiredCapability: 'can_view_source_governance'/)
  assert.match(source.admin, /知识与来源[\s\S]*只读/)
  assert.doesNotMatch(source.admin, /新增用户|删除组织|保存配置|系统健康大屏|上传资料|角色管理/)
})

test('21 Knowledge search and result lists have accessible semantics', () => {
  assert.match(source.knowledgePage, /role="search"/)
  assert.match(source.knowledgePage, /label="搜索组织知识"/)
  assert.match(source.knowledgePage, /<ol v-else class="knowledge-page__list"/)
  assert.match(source.knowledgePage, /aria-current/)
})

test('22 Evidence drawer uses the shared focus-managed overlay', () => {
  assert.match(source.evidenceDrawer, /<AppDrawer/)
  assert.match(source.evidenceDrawer, /@close/)
})

test('23 P7 layouts cover mobile tablet medium and desktop composition breakpoints', () => {
  const visual = source.knowledgePage + source.expertPage + source.admin
  for (const width of ['767px', '1023px', '1279px']) assert.match(visual, new RegExp(width))
})

test('24 P7 production presentation introduces no hardcoded UI color', () => {
  const visual = source.knowledgePage + source.knowledgeContext + source.evidenceItem + source.evidenceList + source.expertPage + source.expertIndex + source.admin
  assert.doesNotMatch(visual, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
})

test('25 P7 does not introduce nested card or arbitrary numeric max-width styling', () => {
  const visual = source.knowledgePage + source.knowledgeContext + source.evidenceItem + source.evidenceList + source.expertPage + source.admin
  assert.doesNotMatch(visual, /<AppCard[\s\S]*<AppCard/)
  const newSurfaces = source.knowledgePage + source.knowledgeContext + source.evidenceItem + source.evidenceList
  assert.doesNotMatch(newSurfaces, /(?:^|[;{])\s*max-width:\s*\d+px/gm)
})
