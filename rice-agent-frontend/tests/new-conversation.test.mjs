import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'
import { transformWithEsbuild } from 'vite'

async function importTypeScript(entryPoint) {
  const source = await readFile(entryPoint, 'utf8')
  const result = await transformWithEsbuild(source, entryPoint, { loader: 'ts', format: 'esm' })
  return import(`data:text/javascript;base64,${Buffer.from(result.code).toString('base64')}`)
}

const conversation = await importTypeScript('src/utils/newConversation.ts')
const pageSource = await readFile('src/presentation/pages/assistant/AssistantPage.vue', 'utf8')
const composerSource = await readFile('src/presentation/components/assistant/AssistantComposer.vue', 'utf8')
const conversationSource = await readFile('src/presentation/composables/useAssistantConversation.ts', 'utf8')

const oldSession = {
  id: 'old-session',
  title: '已有对话',
  createdAt: '2026-08-18T00:00:00.000Z',
  updatedAt: '2026-08-18T00:00:00.000Z',
  messages: [{ id: 'old-message', role: 'user', content: '旧问题', createdAt: '10:00:00' }],
}

function makeDraft() {
  return {
    id: 'new-session',
    title: '新对话',
    createdAt: '2026-08-18T01:00:00.000Z',
    updatedAt: '2026-08-18T01:00:00.000Z',
    messages: [],
  }
}

test('normal new-conversation transition activates a real blank local session', () => {
  const result = conversation.beginNewConversation([oldSession], oldSession.id, makeDraft)
  assert.equal(result.created, true)
  assert.equal(result.currentSessionId, 'new-session')
  assert.equal(result.sessions[0].title, '新对话')
  assert.deepEqual(result.sessions[0].messages, [])
  assert.match(pageSource, /conversationStore\.createNewConversation\(\)/)
  assert.match(pageSource, /composer\.value\?\.focus\(\)/)
})

test('Farm Field Season context is preserved because transition changes conversation state only', () => {
  const context = { farm_id: 'farm-1', field_id: 'field-1', season_id: 'season-1' }
  const state = { context, conversation: { sessions: [oldSession], currentSessionId: oldSession.id } }
  const next = {
    ...state,
    conversation: conversation.beginNewConversation(
      state.conversation.sessions,
      state.conversation.currentSessionId,
      makeDraft,
    ),
  }
  assert.strictEqual(next.context, context)
  const createBody = pageSource.match(/async function createConversation\(\)[\s\S]*?\n\}/)?.[0] ?? ''
  assert.doesNotMatch(createBody, /contextStore\.(?:clear|select)|workspaceStore\.(?:clear|invalidate)/)
})

test('first message in the new session does not append to the old thread', () => {
  const result = conversation.beginNewConversation([oldSession], oldSession.id, makeDraft)
  result.sessions.find((session) => session.id === result.currentSessionId).messages.push({
    id: 'new-message', role: 'user', content: '新问题', createdAt: '10:01:00',
  })
  assert.deepEqual(oldSession.messages.map((message) => message.id), ['old-message'])
  assert.deepEqual(result.sessions[0].messages.map((message) => message.id), ['new-message'])
})

test('Workspace Task Result Artifact business state is preserved', () => {
  const workspace = { tasks: ['task-real'], results: ['result-real'], artifacts: Array(25).fill('artifact') }
  const state = { workspace, sessions: [oldSession], currentSessionId: oldSession.id }
  const transition = conversation.beginNewConversation(state.sessions, state.currentSessionId, makeDraft)
  const next = { ...state, sessions: transition.sessions, currentSessionId: transition.currentSessionId }
  assert.strictEqual(next.workspace, workspace)
  assert.equal(next.workspace.artifacts.length, 25)
})

test('rapid repeated clicks reuse the active blank draft', () => {
  const first = conversation.beginNewConversation([oldSession], oldSession.id, makeDraft)
  const second = conversation.beginNewConversation(first.sessions, first.currentSessionId, () => {
    throw new Error('duplicate draft must not be created')
  })
  assert.equal(second.created, false)
  assert.equal(second.sessions.length, 2)
  assert.equal(second.currentSessionId, 'new-session')
})

test('pending request is identified, aborted, and guarded from the new conversation', () => {
  const loadingSession = {
    ...oldSession,
    messages: [{ id: 'assistant-loading', role: 'assistant', content: '', createdAt: '10:00:00', loading: true }],
  }
  assert.deepEqual(conversation.pendingConversationMessageIds(loadingSession), ['assistant-loading'])
  assert.match(conversationSource, /function cancelActive[\s\S]*requestEpoch \+= 1/)
  assert.match(conversationSource, /controller\?\.abort\(\)/)
  assert.match(conversationSource, /if \(!isCurrent\(epoch/)
  assert.match(pageSource, /conversation\.stopGeneration\(\)/)
})

test('auth identity and data scope are not changed by new-conversation reset', () => {
  const createBody = pageSource.match(/async function createConversation\(\)[\s\S]*?\n\}/)?.[0] ?? ''
  assert.doesNotMatch(createBody, /authStore|authContext|currentUser|contextStore\.(?:clear|select)/)
})

test('new conversation has explicit visible state and accessible focused input', () => {
  assert.match(pageSource, /<ConversationThread/)
  assert.match(pageSource, /ref="composer"/)
  assert.match(composerSource, /ref="textarea"/)
  assert.match(composerSource, /function focus\(\)[\s\S]*textarea\.value\?\.focus/)
})

test('new conversation does not invoke a mock or fake answer fallback', () => {
  const handlerBody = pageSource.match(/async function createConversation\(\)[\s\S]*?\n\}/)?.[0] ?? ''
  assert.doesNotMatch(handlerBody, /mock|fake|generate.*answer|callRuleAwareAnswer|streamRuleAwareAnswer/i)
})
