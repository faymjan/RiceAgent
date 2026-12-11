import assert from 'node:assert/strict'
import test, { after } from 'node:test'
import { mkdtempSync, writeFileSync, readFileSync, rmSync } from 'node:fs'
import { tmpdir } from 'node:os'
import { resolve, join } from 'node:path'
import { spawnSync } from 'node:child_process'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())
const api = await vite.ssrLoadModule('/src/api/agentRouting.ts')
const adapter = await vite.ssrLoadModule('/src/adapters/assistantExecution.ts')

test('A real frontend serializer → backend schema/decision/response → real frontend adapter', () => {
  const dir = mkdtempSync(join(tmpdir(), 'rice-slice1a-'))
  try {
    const requestFile = join(dir, 'request.json')
    const responseFile = join(dir, 'response.json')
    const serialized = api.serializeAgentRouteRequest({ user_query: '生成追肥处方', asset_ids: ['rgb'], requested_tool: 'multispectral_fertilization', execution_freshness: 'FRESH_REQUIRED' })
    writeFileSync(requestFile, JSON.stringify(serialized))
    const backend = resolve('../rice-agent-backend')
    const run = spawnSync(join(backend, '.venv/Scripts/python.exe'), ['tests/run_slice1a.py', '-q', 'tests/test_slice1a_roundtrip.py'], {
      cwd: backend, encoding: 'utf8', env: { ...process.env, SLICE1A_REQUEST_FILE: requestFile, SLICE1A_RESPONSE_FILE: responseFile },
    })
    assert.equal(run.status, 0, run.stdout + run.stderr)
    const raw = JSON.parse(readFileSync(responseFile, 'utf8'))
    assert.equal(raw.orchestration_decision.selected_tool, 'multispectral_fertilization')
    assert.equal(raw.orchestration_decision.fresh_execution_required, true)
    assert.equal(raw.orchestration_decision.submitted, false)
    const mapped = adapter.mapAssistantExecution(raw)
    assert.equal(mapped.status, 'needs_attention')
    assert.equal(mapped.toolSelection.explicitChoice, true)
  } finally { rmSync(dir, { recursive: true }) }
})

test('ordinary decision and candidate choice never manufacture execution permission', () => {
  const value = api.serializeAgentRouteRequest({ user_query: '生成处方', asset_ids: [], requested_tool: 'rgb_fertilization' })
  assert.equal(value.execution_preference, 'PLAN_ONLY')
  assert.equal(api.serializeAgentRouteRequest({ ...value, execution_preference: 'EXECUTE_IF_READY' }).execution_preference, 'EXECUTE_IF_READY')
})

test('missing backend decision cannot be manufactured from text or candidate order', () => {
  const raw = { task_type: 'RGB_FERTILIZATION', selected_algorithms: ['rgb_fertilization'], eligibility: [], execution_status: 'plan_ready', execution_steps: [], task_ids: [], result_ids: [], warnings: [], blocked_reasons: [], answer: '', safety_status: '' }
  assert.equal(adapter.mapAssistantExecution(raw, '选择M3M').toolSelection, null)
})

test('reading and reusing a historical result never claim a new execution completed', () => {
  for (const decision_type of ['READ_EXISTING_RESULT', 'REUSE_EXISTING_RESULT']) {
    const raw = { task_type: 'RGB_FERTILIZATION', selected_algorithms: ['rgb_fertilization'], eligibility: [], execution_status: 'success', execution_steps: [], task_ids: ['original-task'], result_ids: ['original-result'], warnings: [], blocked_reasons: [], answer: '', safety_status: '', orchestration_decision: { decision_type, candidate_tools: [], decision_basis: [], human_explanation: '本次使用原结果，没有创建任务。', artifact_readability: 'READABLE', submitted: false } }
    const mapped = adapter.mapAssistantExecution(raw)
    assert.equal(mapped.statusLabel, decision_type === 'READ_EXISTING_RESULT' ? '已读取' : '已复用')
    assert.doesNotMatch(mapped.title, /已生成|执行完成/)
    assert.ok(mapped.stages.every(stage => stage.id !== 'routing'))
  }
})
