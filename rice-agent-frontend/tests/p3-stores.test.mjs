import assert from 'node:assert/strict'
import test, { after, beforeEach } from 'node:test'
import { createPinia, setActivePinia } from 'pinia'
import { createServer } from 'vite'

const vite = await createServer({ logLevel: 'silent', appType: 'custom', server: { middlewareMode: true } })
after(() => vite.close())

const authModule = await vite.ssrLoadModule('/src/stores/auth.ts')
const contextModule = await vite.ssrLoadModule('/src/stores/context.ts')
const conversationModule = await vite.ssrLoadModule('/src/stores/conversation.ts')
const workspaceModule = await vite.ssrLoadModule('/src/stores/workspace.ts')
const clientModule = await vite.ssrLoadModule('/src/api/client.ts')

beforeEach(() => setActivePinia(createPinia()))

class MemoryStorage {
  constructor(entries = []) { this.values = new Map(entries) }
  getItem(key) { return this.values.has(key) ? this.values.get(key) : null }
  setItem(key, value) { this.values.set(key, String(value)) }
  removeItem(key) { this.values.delete(key) }
}

const capabilities = new Proxy({}, { get: () => false })
const authContext = (userId = 'user_a', orgId = 'org_a') => ({
  user_id: userId,
  display_name: userId,
  org_id: orgId,
  role: 'user',
  is_platform_admin: false,
  is_org_admin: false,
  source: 'session',
  scope_summary: {
    org_scope: orgId, farm_scope: 'assigned_only', field_scope: 'assigned_only',
    algorithm_task_scope: 'created_only', result_file_scope: 'inherits_task',
    chat_context_scope: 'assigned_context', menu_profile: 'user', assignment_state: 'assigned_field',
    assigned_farm_count: 1, assigned_field_count: 1,
  },
  ui_capabilities: capabilities,
  warnings: [],
})

const noOpAuthServices = (context = authContext()) => ({
  getContext: async () => context,
  login: async () => ({ authenticated: true, user_id: context.user_id, display_name: context.display_name, org_id: context.org_id, role: context.role }),
  logout: async () => {},
})

const farm = { farm_id: 'farm_1', org_id: 'org_a', farm_name: '一号农场', created_at: '', updated_at: '' }
const field = { field_id: 'field_1', farm_id: 'farm_1', field_name: '一号田块', created_at: '', updated_at: '' }
const season = { season_id: 'season_1', farm_id: 'farm_1', field_id: 'field_1', season_name: '2026', year: 2026, crop: 'rice', created_at: '', updated_at: '' }
const catalog = {
  farms: [farm], fields: [field], seasons: [season],
  assets: [{ asset_id: 'asset_1', asset_name: '影像', asset_kind: 'rgb', status: 'READY', eligibility: 'CANDIDATE', eligibility_reason: '', has_result: false }],
  recent_results: [], recent_tasks: [],
}

test('auth store is the single restore authority and scopes dependent stores once', async () => {
  let fetches = 0
  const auth = authModule.useAuthStore()
  const restored = await auth.restore({ ...noOpAuthServices(), getContext: async () => { fetches += 1; return authContext() } })
  assert.equal(restored, true)
  assert.equal(fetches, 1)
  assert.equal(auth.contextFetchCount, 1)
  assert.equal(auth.authStatus, 'authenticated')
  assert.equal(auth.currentUser.id, 'user_a')
  assert.deepEqual(contextModule.useContextStore().ownerScope, { userId: 'user_a', orgId: 'org_a' })
  assert.deepEqual(conversationModule.useConversationStore().ownerScope, { userId: 'user_a', orgId: 'org_a' })
  assert.deepEqual(workspaceModule.useWorkspaceStore().ownerScope, { userId: 'user_a', orgId: 'org_a' })
})

test('restore and login failures fail closed while login success reuses the sole context fetch path', async () => {
  const auth = authModule.useAuthStore()
  assert.equal(await auth.restore({ ...noOpAuthServices(), getContext: async () => { throw new Error('401') } }), false)
  assert.equal(auth.authStatus, 'logged_out')

  assert.equal(await auth.loginWithCredentials(
    { identifier: 'user', password: 'bad' },
    { ...noOpAuthServices(), login: async () => { throw new clientModule.ApiRequestError(401, 'bad') } },
  ), false)
  assert.equal(auth.loginError, '账号或密码错误。')

  let loginCalls = 0
  let contextCalls = 0
  assert.equal(await auth.loginWithCredentials(
    { identifier: 'user', password: 'good' },
    {
      ...noOpAuthServices(),
      login: async () => { loginCalls += 1 },
      getContext: async () => { contextCalls += 1; return authContext() },
    },
  ), true)
  assert.equal(loginCalls, 1)
  assert.equal(contextCalls, 1)
  assert.equal(auth.authStatus, 'authenticated')
})

test('logout clears all user-scoped stores and stale auth restore cannot revive the session', async () => {
  let resolveRestore
  const deferred = new Promise((resolve) => { resolveRestore = resolve })
  const auth = authModule.useAuthStore()
  const pending = auth.restore({ ...noOpAuthServices(), getContext: async () => deferred })
  assert.equal(auth.authStatus, 'restoring')
  auth.handleAuthenticationRequired()
  resolveRestore(authContext())
  assert.equal(await pending, false)
  assert.equal(auth.authStatus, 'logged_out')
  assert.equal(auth.loginPending, false)

  let resolveLogin
  const deferredLogin = new Promise((resolve) => { resolveLogin = resolve })
  const pendingLogin = auth.loginWithCredentials(
    { identifier: 'user', password: 'pending' },
    { ...noOpAuthServices(), login: async () => deferredLogin },
  )
  assert.equal(auth.loginPending, true)
  auth.handleAuthenticationRequired()
  resolveLogin({ authenticated: true })
  assert.equal(await pendingLogin, false)
  assert.equal(auth.loginPending, false)
  assert.equal(auth.authStatus, 'logged_out')

  await auth.restore(noOpAuthServices())
  conversationModule.useConversationStore().createNewConversation(() => ({ id: 'conversation_1', title: 'A', createdAt: '', updatedAt: '', messages: [] }))
  workspaceModule.useWorkspaceStore().catalog = catalog
  await auth.logoutCurrentSession(noOpAuthServices())
  assert.equal(auth.authStatus, 'logged_out')
  assert.equal(auth.currentUser, null)
  assert.equal(contextModule.useContextStore().ownerScope, null)
  assert.equal(conversationModule.useConversationStore().sessions.length, 0)
  assert.equal(workspaceModule.useWorkspaceStore().assets.length, 0)
})

test('context store confirms only authorized selections and keeps route intent unconfirmed', () => {
  const context = contextModule.useContextStore()
  context.setOwnerScope({ userId: 'user_a', orgId: 'org_a' }, new MemoryStorage())
  context.setRequestedFieldIntent('field_not_loaded')
  assert.equal(context.requestedIntent.fieldId, 'field_not_loaded')
  assert.equal(context.currentField, null)

  const token = context.beginHydration()
  assert.equal(context.applyAuthorizedWorkspace(token, catalog, { farmId: 'farm_1', fieldId: 'field_1', seasonId: 'season_1' }), true)
  assert.equal(context.currentField.field_id, 'field_1')
  assert.equal(context.selectField('field_unauthorized'), false)
  assert.equal(context.currentField.field_id, 'field_1')
  assert.equal(context.selectSeason('season_unauthorized'), false)
  context.clearScopedState()
  assert.equal(context.ownerScope, null)
  assert.deepEqual(context.selection, { farmId: '', fieldId: '', seasonId: '' })
})

test('conversation storage is isolated by user and org and quarantines legacy unscoped data', () => {
  const legacySession = [{ id: 'legacy', title: '旧对话', createdAt: '', updatedAt: '', messages: [] }]
  const storage = new MemoryStorage([['rice_agent_chat_sessions_v1', JSON.stringify(legacySession)]])
  const conversations = conversationModule.useConversationStore()

  conversations.setScope({ userId: 'user_a', orgId: 'org_a' }, storage)
  assert.equal(conversations.legacyUnscopedStoragePresent, true)
  assert.equal(conversations.sessions.length, 0)
  assert.equal(conversations.createNewConversation(() => ({ id: 'scoped_a', title: 'A', createdAt: '', updatedAt: '', messages: [] })), 'scoped_a')
  assert.equal(conversations.selectConversationFromRoute('scoped_a'), true)
  assert.equal(conversations.selectConversationFromRoute('legacy'), false)

  conversations.setScope({ userId: 'user_b', orgId: 'org_a' }, storage)
  assert.equal(conversations.sessions.length, 0)
  conversations.setScope({ userId: 'user_a', orgId: 'org_b' }, storage)
  assert.equal(conversations.sessions.length, 0)
  conversations.setScope({ userId: 'user_a', orgId: 'org_a' }, storage)
  assert.deepEqual(conversations.sessions.map((item) => item.id), ['scoped_a'])
  assert.equal(conversations.activeConversationId, 'scoped_a')
  assert.equal(JSON.parse(storage.getItem('rice_agent_chat_sessions_v1'))[0].id, 'legacy')
})

test('conversation route seam distinguishes explicit navigation from route selection', () => {
  const conversations = conversationModule.useConversationStore()
  conversations.setScope({ userId: 'user_a', orgId: 'org_a' }, new MemoryStorage())
  conversations.createNewConversation(() => ({ id: 'conversation_1', title: 'A', createdAt: '', updatedAt: '', messages: [] }))
  const sequence = conversations.routeRequest.sequence
  assert.equal(conversations.selectConversationFromRoute('conversation_1'), true)
  assert.equal(conversations.routeRequest.sequence, sequence)
  assert.equal(conversations.selectConversationFromRoute('missing'), false)
  conversations.requestConversationRoute(null)
  assert.equal(conversations.routeRequest.sequence, sequence + 1)
})

test('workspace catalogs are scoped and stale responses cannot cross a user switch', async () => {
  const context = contextModule.useContextStore()
  const workspace = workspaceModule.useWorkspaceStore()
  context.setOwnerScope({ userId: 'user_a', orgId: 'org_a' }, new MemoryStorage())
  workspace.setOwnerScope({ userId: 'user_a', orgId: 'org_a' })

  let resolveCatalog
  const pendingCatalog = new Promise((resolve) => { resolveCatalog = resolve })
  const pending = workspace.refreshCatalog({ loadContext: async () => pendingCatalog })
  workspace.setOwnerScope({ userId: 'user_b', orgId: 'org_b' })
  context.setOwnerScope({ userId: 'user_b', orgId: 'org_b' }, new MemoryStorage())
  resolveCatalog(catalog)
  assert.equal(await pending, false)
  assert.equal(workspace.assets.length, 0)

  const multiFarmCatalog = { ...catalog, farms: [farm, { ...farm, farm_id: 'farm_2', farm_name: '二号农场' }] }
  assert.equal(await workspace.refreshCatalog({ loadContext: async () => multiFarmCatalog }), true)
  assert.equal(workspace.assets[0].asset_id, 'asset_1')
  workspace.invalidateRequests()
  assert.ok(workspace.invalidationMarker > 0)
  workspace.clearScopedState()
  assert.equal(workspace.ownerScope, null)
  assert.equal(workspace.catalog.assets.length, 0)
})
