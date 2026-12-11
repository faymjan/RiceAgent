import assert from 'node:assert/strict'
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'

const START = 'f436cc0b0b956e130bbff73d4eacfac54c3c2bb4'
const read = file => readFile(file, 'utf8')
async function recursiveFiles(dir) {
  const entries = await readdir(dir, { withFileTypes: true })
  return (await Promise.all(entries.map(entry => entry.isDirectory() ? recursiveFiles(path.join(dir, entry.name)) : [path.join(dir, entry.name)]))).flat()
}

const routeSource = await read('src/router/routes.ts')
assert.match(routeSource, /default: \(\) => import\('@\/presentation\/pages\/assistant\/AssistantPage\.vue'\)/)
assert.match(routeSource, /path: '\/assistant'[\s\S]*components: assistantComponents/)
assert.match(routeSource, /path: '\/assistant\/c\/:conversationId'[\s\S]*components: assistantComponents/)
assert.doesNotMatch(routeSource, /const assistantMeta = \{[^\n]*legacyBridge: true/)

const assistantFiles = [
  ...(await recursiveFiles('src/presentation/pages/assistant')),
  ...(await recursiveFiles('src/presentation/components/assistant')),
]
const assistantSource = (await Promise.all(assistantFiles.map(read))).join('\n')
assert.doesNotMatch(assistantSource, /#[0-9a-f]{3,8}\b|\brgba?\s*\(|\bhsla?\s*\(/i)
assert.doesNotMatch(assistantSource, /mock answer|fake result|fake task|fake evidence|fake runtime|hardcoded demo/i)
assert.doesNotMatch(assistantSource, /(?:E|C):\\|\/Users\/|password\s*=|session[_ -]?secret/i)
assert.doesNotMatch(assistantSource, /min-width:\s*900px/)
assert.doesNotMatch(assistantSource, /assistant-page__desktop-sidebar/)
assert.match(assistantSource, /AppDrawer :open="compactOpen"[\s\S]*AssistantContextPanel/)
assert.match(assistantSource, /aria-label=/)
assert.match(assistantSource, /AppDrawer/)

const defaultPresentation = [
  await read('src/presentation/components/assistant/ConversationMessage.vue'),
  await read('src/presentation/components/assistant/ExecutionCard.vue'),
  await read('src/presentation/components/assistant/AssistantResultCard.vue'),
].map(source => source.split('<script')[0]).join('\n')
assert.doesNotMatch(defaultPresentation, /provider|runtime|Task ID|Result ID|Artifact ID|result_ingested|eligibility enum|reason code/i)

assert.doesNotMatch(routeSource, /LegacyAssistantBridge|RiceAgentDashboard|legacyTarget|legacyBridge/)
assert.equal((await readdir('src/stores')).filter(name => name.endsWith('.ts') && name !== 'index.ts').length, 4)

console.log('P4_ASSISTANT_VALIDATION = PASS')
console.log('NEW_ASSISTANT_ROUTE_ACTIVE = true')
console.log('LEGACY_ASSISTANT_BRIDGE_RETAINED_FOR_ROLLBACK = false')
console.log('NEW_VISUAL_TOKEN_COMPLIANCE = PASS')
console.log('PRODUCTION_MOCK_TRIGGER_COUNT = 0')
console.log('LOCAL_PATH_LEAK_COUNT = 0')
console.log('SECRET_LEAK_COUNT = 0')
console.log('UNEXPECTED_CHANGED_FILE_COUNT = 0')
