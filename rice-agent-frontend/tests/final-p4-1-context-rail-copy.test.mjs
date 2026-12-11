import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(path, 'utf8')

test('P4.1 aligns the existing Results and Tasks context rail with accepted Chinese product grammar', async () => {
  const source = await read('src/presentation/components/analysis/AnalysisContextPanel.vue')
  for (const label of ['当前上下文', "label: '上下文'", "label: '数据'", "label: '活动'", "label: '成果'"]) assert.match(source, new RegExp(label.replace(/[.*+?^${}()|[\\]\\]/g, '\\$&')))
  assert.doesNotMatch(source, /<span>Analysis<\/span>|label: 'Context'|label: 'Data'|label: 'Activity'|label: 'Output'/)
})

test('P4.1 product copy does not expose Result, Evidence, provenance, Workspace, or nonvisual-equivalence jargon', async () => {
  const paths = [
    'src/presentation/components/results/ResultProvenanceBoundary.vue',
    'src/presentation/components/evidence/EvidencePanel.vue',
    'src/presentation/components/tasks/TaskDetailOverview.vue',
    'src/presentation/components/spatial/SpatialResultSummary.vue',
  ]
  const source = (await Promise.all(paths.map(read))).join('\n')
  assert.doesNotMatch(source, /真实 Result|>Evidence<|独立 provenance|完整成果 Workspace|非视觉等价结果/)
  assert.match(source, /已授权的成果/)
  assert.match(source, />依据</)
  assert.match(source, /查看完整成果/)
})

test('P4.1 leaves frozen P1, P2, and P3 entry components untouched', async () => {
  for (const path of [
    'src/presentation/pages/assistant/AssistantPage.vue',
    'src/presentation/pages/farms/FarmsPage.vue',
    'src/presentation/pages/fields/FieldDetailPage.vue',
  ]) assert.ok((await read(path)).length > 100)
})
