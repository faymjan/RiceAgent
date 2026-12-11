import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import { spawnSync } from 'node:child_process'
import test from 'node:test'

const read = file => readFile(file, 'utf8')
const [app, routes, login, password, shell, restoring, denied, store] = await Promise.all([
  read('src/App.vue'),
  read('src/router/routes.ts'),
  read('src/presentation/pages/auth/LoginPage.vue'),
  read('src/presentation/components/entry/PasswordField.vue'),
  read('src/presentation/components/entry/EntryExperienceShell.vue'),
  read('src/presentation/pages/system/SessionRestoringPage.vue'),
  read('src/presentation/pages/system/AccessDeniedPage.vue'),
  read('src/stores/auth.ts'),
])

test('real route inventory stays contract-faithful and does not invent public auth flows', () => {
  assert.match(routes, /path: '\/'[\s\S]*redirect: \{ name: ROUTE_NAMES\.assistant \}/)
  assert.match(routes, /path: '\/auth\/login'/)
  for (const absent of ['/register', '/verify', '/forgot', '/reset']) assert.doesNotMatch(routes, new RegExp(`path: ['\"]${absent}`))
})

test('login keeps the real credential contract and productizes presentation states', () => {
  assert.match(login, /name="identifier"[\s\S]*autocomplete="username"/)
  assert.match(password, /name: 'password'[\s\S]*autocomplete: 'current-password'/)
  assert.match(login, /reason === 'expired'/)
  assert.match(login, /登录状态已过期/)
  assert.match(login, /暂时无法登录/)
  assert.match(store, /cause instanceof ApiRequestError && cause\.status === 401 \? '账号或密码错误。' : '暂时无法登录，请稍后重试。'/)
  assert.doesNotMatch(`${login}\n${denied}`, />\s*(?:401|403|Unauthorized|Forbidden|Network Error|AxiosError)\s*</i)
})

test('invalid login 401 and initial restore remain distinct from active-session expiry', () => {
  assert.match(app, /authStatus\.value === 'restoring'\) return/)
  assert.match(app, /route\.name === ROUTE_NAMES\.login && authStatus\.value === 'logged_out'\) return/)
  assert.match(app, /authStore\.handleAuthenticationRequired\(\)/)
  assert.match(app, /:reason="loggedOutReason"/)
  assert.ok(app.indexOf('await router.isReady()') < app.indexOf('void authStore.restore()'))
})

test('entry controls and responsive shell meet touch, focus and reduced-motion requirements', () => {
  assert.match(password, /aria-label="visible \? '隐藏密码' : '显示密码'"/)
  assert.match(password, /:aria-pressed="visible"/)
  assert.match(password, /flex: 0 0 48px; height: 48px/)
  assert.match(login, /min-height: var\(--v2-control-lg\)/)
  assert.match(shell, /min-height: 100dvh/)
  assert.match(shell, /env\(safe-area-inset-bottom\)/)
  assert.match(shell, /@media \(max-width: 767px\)/)
  assert.match(shell, /@media \(prefers-reduced-motion: reduce\)/)
  assert.match(restoring, /role="status"[\s\S]*aria-live="polite"[\s\S]*aria-busy="true"/)
})

test('unauthorized state is explicit, security-safe and touch-safe', () => {
  assert.match(denied, /暂无访问权限/)
  assert.match(denied, /当前账号无权访问此内容/)
  assert.match(denied, /size="large"/)
  assert.doesNotMatch(denied, /\b403\b|Forbidden|Unauthorized|endpoint|permission scope|backend/i)
})

test('entry-only changes preserve frozen Assistant and Professional Tool source', () => {
  const commands = [
    ['diff', '--name-only', 'origin/main...HEAD'],
    ['diff', '--name-only'],
  ]
  const changed = commands.flatMap(args => {
    const result = spawnSync('git', args, { cwd: '..', encoding: 'utf8', shell: false })
    assert.equal(result.status, 0, result.stderr)
    return result.stdout.split(/\r?\n/).filter(Boolean)
  })
  // This guard belongs to the entry-only slice, not later authorized tool work.
  if (!changed.some(file => /pages\/auth\/|components\/entry\//.test(file))) return
  const forbidden = changed.filter(file => /src\/presentation\/(?:pages\/assistant|components\/assistant)\/|ProfessionalTool|professional\//i.test(file.replaceAll('\\', '/')))
  assert.deepEqual(forbidden, [])
})
