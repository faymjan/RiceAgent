import assert from 'node:assert/strict'
import test from 'node:test'
import { readFile } from 'node:fs/promises'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

const root = resolve(fileURLToPath(new URL('..', import.meta.url)))
const read = (path) => readFile(resolve(root, path), 'utf8')

const [store, page, thread, composer, choice, result, plan, message, execution, fixture] = await Promise.all([
  read('src/stores/conversation.ts'),
  read('src/presentation/pages/assistant/AssistantPage.vue'),
  read('src/presentation/components/assistant/ConversationThread.vue'),
  read('src/presentation/components/assistant/AssistantComposer.vue'),
  read('src/presentation/components/assistant/ToolSelectionExplanation.vue'),
  read('src/presentation/components/assistant/AssistantResultCard.vue'),
  read('src/presentation/components/assistant/AgentActionPlan.vue'),
  read('src/presentation/components/assistant/ConversationMessage.vue'),
  read('src/presentation/components/assistant/ExecutionCard.vue'),
  read('tests/fixtures/final-ui-visual-fixture-harness.ts'),
])

test('P2 keeps draft ownership scoped by user, organization, and conversation', () => {
  assert.match(store, /rice_agent_conversation_drafts_v1/)
  assert.match(store, /conversationDrafts/)
  assert.match(store, /activeConversationId\.value \? conversationDrafts\.value/)
  assert.doesNotMatch(store, /if \(activeConversationId\.value !== id\) draft\.value = ''/)
})

test('P2 restores scoped conversation scroll and protects the final content above the composer', () => {
  assert.match(thread, /rice_agent_conversation_scroll_v1/)
  assert.match(thread, /sessionStorage/)
  assert.match(thread, /--assistant-thread-safe-inset/)
  assert.match(thread, /回到最新/)
  assert.match(composer, /ResizeObserver/)
  assert.match(page, /--assistant-composer-safe-inset/)
  assert.doesNotMatch(composer, /background: var\(--v2-color-bg-canvas\)/)
})

test('P2 tool choice is explicit, keyboard-operable, and starts unselected', () => {
  assert.match(choice, /role="radiogroup"/)
  assert.match(choice, /role="radio"/)
  assert.match(choice, /:disabled="!selectedTool"/)
  assert.match(choice, /selectedTool = ref\(''\)/)
  assert.doesNotMatch(choice, /推荐|更准确|最适合/)
})

test('P2 preserves existing-result priority without a fake score or automatic replacement', () => {
  assert.match(result, /已有成果/)
  assert.match(result, /打开完整结果/)
  assert.match(result, /解释结果/)
  assert.match(result, /重新分析/)
  assert.doesNotMatch(result, /confidence|新鲜|有效期|推荐/i)
})

test('P2 separates plan, public execution state, and M3M safety without normal reasoning exposure', () => {
  assert.match(plan, /处理步骤已完成/)
  assert.match(plan, /aria-expanded/)
  assert.match(execution, /影像中的波段顺序尚未得到可信确认/)
  assert.match(execution, /查看数据原因/)
  assert.doesNotMatch(message.split('<script')[0], /高级详情|thinkingSteps|Lifecycle/)
})

test('P2 visual fixture remains test-only and covers required Assistant states', () => {
  for (const id of ['visual-action-plan-001', 'visual-m3m-fail-closed-001', 'visual-tool-choice-001', 'visual-source-evidence-001', 'visual-error-001', 'visual-long-conversation-001']) assert.match(fixture, new RegExp(id))
  assert.match(fixture, /TEST ONLY/)
})
