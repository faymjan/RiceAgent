import { readFile } from 'node:fs/promises'

const read = path => readFile(new URL(`../${path}`, import.meta.url), 'utf8')
const sources = Object.fromEntries(await Promise.all([
  'src/api/agentRouting.ts',
  'src/adapters/assistantExecution.ts',
  'src/adapters/assistantOrchestration.ts',
  'src/presentation/services/assistantExecution.ts',
  'src/presentation/composables/useAssistantExecution.ts',
  'src/presentation/components/assistant/ToolSelectionExplanation.vue',
  'src/presentation/components/assistant/AgentActionPlan.vue',
].map(async path => [path, await read(path)])))
const all = Object.values(sources).join('\n')
const checks = {
  OPTIONAL_DECISION_CONTRACT: /orchestration_decision\?:/.test(sources['src/api/agentRouting.ts']),
  OPTIONAL_ACTION_PLAN_CONTRACT: /action_plan\?:/.test(sources['src/api/agentRouting.ts']),
  BACKEND_DECISION_CONSUMPTION: /raw\.orchestration_decision/.test(sources['src/adapters/assistantExecution.ts']),
  BACKEND_ACTION_PLAN_CONSUMPTION: /raw\.action_plan/.test(sources['src/adapters/assistantExecution.ts']),
  NEEDS_USER_CHOICE_UX: /selection\.choices/.test(sources['src/presentation/components/assistant/ToolSelectionExplanation.vue']),
  CHOICE_BACKEND_CONTINUATION: /requested_tool/.test(sources['src/presentation/services/assistantExecution.ts']),
  DUPLICATE_SUBMIT_GUARD: /inFlight\.has/.test(sources['src/presentation/composables/useAssistantExecution.ts']),
  NO_FAKE_RANKING: !/TOOL_SCORE|ACCURACY_SCORE|PREFERRED_TOOL_ORDER|RGB_PRIORITY/.test(all),
  NO_FAKE_CONFIDENCE: !/置信度|confidence\s*[:=]/i.test(sources['src/presentation/components/assistant/ToolSelectionExplanation.vue']),
  NO_MULTI_TOOL_FUSION: !/average_results|fusion_result|融合剂量|自动平均/i.test(all),
  NO_FRESHNESS_WINDOW: !/7天|30天|seven.days|thirty.days/i.test(all),
  NORMAL_UI_NO_RAW_DECISION: !/REUSE_EXISTING_RESULT|NEEDS_USER_CHOICE|ONLY_ELIGIBLE_TOOL/.test(sources['src/presentation/components/assistant/ToolSelectionExplanation.vue']),
}
for (const [name, passed] of Object.entries(checks)) {
  if (!passed) throw new Error(`P7.2 validation failed: ${name}`)
}
console.log('P7_2_FRONTEND_VALIDATION = PASS')
for (const name of Object.keys(checks)) console.log(`${name} = PASS`)
