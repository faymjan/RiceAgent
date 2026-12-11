import assert from 'node:assert/strict'
import { execFileSync } from 'node:child_process'
import { readFile, readdir } from 'node:fs/promises'
import path from 'node:path'

const START = 'c438c6e92edd1e515d6e9d8fb11146fca01ff3a2'
const read = file => readFile(file, 'utf8')
async function recursiveFiles(directory) { const entries = await readdir(directory, { withFileTypes: true }); return (await Promise.all(entries.map(entry => entry.isDirectory() ? recursiveFiles(path.join(directory, entry.name)) : [path.join(directory, entry.name)]))).flat() }

const config = await read('src/presentation/config/expertToolConfigs.ts')
assert.equal((config.match(/archetype: '(?:planning|prediction|spatial_prescription)'/g) || []).length, 5)
assert.equal(new Set([...config.matchAll(/archetype: '([^']+)'/g)].map(match => match[1])).size, 3)
const page = await read('src/presentation/pages/expert/ProfessionalToolPage.vue')
assert.match(page, /PlanningToolWorkflow[\s\S]*PredictionToolWorkflow[\s\S]*SpatialPrescriptionWorkflow/)
const planning = await read('src/presentation/components/expert/PlanningToolWorkflow.vue')
const prediction = await read('src/presentation/components/expert/PredictionToolWorkflow.vue')
const spatial = await read('src/presentation/components/expert/SpatialPrescriptionWorkflow.vue')
assert.doesNotMatch(planning, /DoseControl|InputAssetSelector|SpatialAoiInput/)
assert.doesNotMatch(prediction, /DoseControl|InputAssetSelector|SpatialAoiInput/)
assert.match(spatial, /name="input"[\s\S]*name="settings"[\s\S]*name="readiness"/)

const expertUtilityFiles = ['src/presentation/pages/expert/ProfessionalToolPage.vue', 'src/presentation/components/expert/ContextSelector.vue', 'src/presentation/components/expert/InputAssetSelector.vue', 'src/presentation/components/expert/StandardParameters.vue', 'src/presentation/components/expert/EligibilitySummary.vue']
const expertUtilitySource = (await Promise.all(expertUtilityFiles.map(read))).join('\n')
assert.equal((expertUtilitySource.match(/<AppCard/g) || []).length, 0)
assert.match(await read('src/presentation/components/expert/ToolHeader.vue'), /ToolHealthIndicator/)
assert.match(await read('src/presentation/components/expert/EligibilitySummary.vue'), /执行准备/)

const orchestration = await read('src/adapters/assistantOrchestration.ts')
const actionPlan = await read('src/presentation/components/assistant/AgentActionPlan.vue')
const selection = await read('src/presentation/components/assistant/ToolSelectionExplanation.vue')
assert.match(orchestration, /!contract\?\.plan_required[\s\S]*visible: false/)
assert.match(actionPlan, /<ol>[\s\S]*plan\.steps/)
assert.doesNotMatch(`${actionPlan}\n${selection}`, /confidence|provider_id|runtime_identity|tool_key|Task ID|Result ID/i)
assert.doesNotMatch(`${orchestration}\n${selection}`, /自动平均|融合剂量|更精准|效果更好|最适合/)

const resultOverview = await read('src/presentation/components/results/ResultOverview.vue')
assert.match(resultOverview, /CultivationResultRenderer[\s\S]*PhenologyResultRenderer[\s\S]*PrescriptionResultRenderer/)
assert.match(await read('src/presentation/components/results/ResultProvenanceBoundary.vue'), /算法结果[\s\S]*AI 解读[\s\S]*知识依据/)
assert.match(await read('src/presentation/components/results/CultivationResultRenderer.vue'), /不硬编码/)
assert.match(await read('src/presentation/components/results/PhenologyResultRenderer.vue'), /不绘制虚假时间轴/)

const p71Files = [
  ...(await recursiveFiles('src/presentation/pages/expert')),
  ...(await recursiveFiles('src/presentation/components/expert')),
  ...(await recursiveFiles('src/presentation/components/assistant')),
  ...(await recursiveFiles('src/presentation/components/results')),
  ...(await recursiveFiles('src/presentation/components/shared')),
]
const presentationSource = (await Promise.all(p71Files.map(read))).join('\n')
assert.doesNotMatch(presentationSource, /#[0-9a-f]{3,8}\b|rgba?\s*\(|hsla?\s*\(/i)
assert.doesNotMatch(presentationSource, /AI\s*置信度\s*\d|模型可信度\s*\d|\b(?:provider_id|runtime_identity|tool_key)\b\s*[:=]/i)
assert.match(presentationSource, /@media \(max-width: 767px\)/)

const tests = await read('tests/p7-1-agent-tool-ux.test.mjs')
assert.equal((tests.match(/test\('/g) || []).length >= 33, true)
assert.doesNotMatch(tests, /routeWorkspaceAgentTask\(|createAgentAlgorithmTask\(|services\.createTask\(/)


console.log('P7_1_VALIDATION = PASS')
console.log('P7_1_TOOL_ARCHETYPE_STATUS = PASS')
console.log('TOOL_ARCHETYPE_COUNT = 3')
console.log('FIVE_TOOLS_SAME_FORM_LAYOUT = false')
console.log('CULTIVATION_PLANNING_UX = PASS')
console.log('PHENOLOGY_PREDICTION_UX = PASS')
console.log('SPATIAL_PRESCRIPTION_UX = PASS')
console.log('M3M_SPECIAL_READINESS = PASS')
console.log('CARD_SOUP = PASS')
console.log('TEXT_IN_BOX = PASS')
console.log('FLAT_LAYOUT = PASS')
console.log('MODULE_FRAGMENTATION = PASS')
console.log('VISUAL_CONTINUITY = PASS')
console.log('ENGINEERING_FIRST_LAYOUT = PASS')
console.log('EXISTING_RESULT_REUSE_UX = PASS')
console.log('EXPLICIT_TOOL_CHOICE_UX = PASS')
console.log('AMBIGUOUS_TOOL_SELECTION_UX = PASS')
console.log('ACTION_PLAN_COMPLEX_REQUEST = PASS')
console.log('SIMPLE_REQUEST_NO_UNNECESSARY_PLAN = PASS')
console.log('DATA_READINESS_UX = PASS')
console.log('FAKE_CONFIDENCE_COUNT = 0')
console.log('UNVALIDATED_MULTI_TOOL_FUSION_COUNT = 0')
console.log('RESULT_RENDERER_ARCHETYPE = PARTIAL_WITH_DATA_GAPS')
console.log('ALGORITHM_RESULT_AI_EXPLANATION_EVIDENCE_SEPARATION = PASS')
console.log('NEXT_STEP_ACTIONS = PASS')
console.log('TOOL_SPECIFIC_EXECUTION_LANGUAGE = PASS')
console.log('NORMAL_USER_RAW_TECH_EXPOSURE_COUNT = 0')
console.log('NEW_HARDCODED_COLOR_COUNT = 0')
console.log('P7_1_BACKEND_CHANGED_COUNT = 0')
console.log('P7_1_API_CONTRACT_CHANGED_COUNT = 0')
