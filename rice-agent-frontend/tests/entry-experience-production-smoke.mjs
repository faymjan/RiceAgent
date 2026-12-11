/** TEST ONLY: production-dist route/auth smoke for the final entry experience. */
import { spawn } from 'node:child_process'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'
import { chromium } from 'playwright'

const frontendOrigin = 'http://127.0.0.1:58210'
const backendOrigin = 'http://127.0.0.1:58291'
const outputRoot = path.resolve('..', 'entry_experience_runtime', 'gates')
const processes = []

function launch(command, args, label, environment = {}) {
  const child = spawn(command, args, { cwd: process.cwd(), env: { ...process.env, ...environment }, stdio: ['ignore', 'pipe', 'pipe'], windowsHide: true })
  child.stdout.setEncoding('utf8'); child.stderr.setEncoding('utf8')
  let stdout = ''; let stderr = ''
  child.stdout.on('data', chunk => { stdout += chunk }); child.stderr.on('data', chunk => { stderr += chunk })
  processes.push({ child, label, logs: () => ({ stdout, stderr }) })
}

async function waitFor(url, timeoutMs = 30_000) {
  const deadline = Date.now() + timeoutMs
  while (Date.now() < deadline) {
    try { if ((await fetch(url)).ok) return } catch {}
    await new Promise(resolve => setTimeout(resolve, 200))
  }
  throw new Error(`Timed out waiting for ${url}`)
}

const cors = { 'access-control-allow-origin': frontendOrigin, 'access-control-allow-credentials': 'true', 'content-type': 'application/json' }
async function unauthenticated(page, loginStatus = null) {
  await page.route(`${backendOrigin}/api/auth/context*`, route => route.fulfill({ status: 401, headers: cors, body: '{"detail":"unauthenticated"}' }))
  if (loginStatus) await page.route(`${backendOrigin}/api/auth/login*`, route => route.fulfill({ status: loginStatus, headers: cors, body: JSON.stringify({ detail: loginStatus === 401 ? 'invalid credentials' : 'unavailable' }) }))
}

async function run() {
  await mkdir(outputRoot, { recursive: true })
  launch(process.execPath, ['tests/fixtures/final-ui-visual-fixture-backend.mjs'], 'backend', { FINAL_UI_FIXTURE_PORT: '58291' })
  await waitFor(`${backendOrigin}/__fixture/health`)
  launch(process.execPath, ['node_modules/vite/bin/vite.js', 'preview', '--host', '127.0.0.1', '--port', '58210', '--strictPort'], 'preview')
  await waitFor(frontendOrigin)

  const browser = await chromium.launch({ headless: true })
  const results = []
  try {
    const execute = async (id, setup, action, verify, headers = {}) => {
      const context = await browser.newContext({ viewport: { width: 1440, height: 900 }, reducedMotion: 'reduce', extraHTTPHeaders: headers })
      const page = await context.newPage()
      const consoleErrors = []; const pageErrors = []
      page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
      page.on('pageerror', error => pageErrors.push(error.message))
      await setup(page)
      const fact = await action(page)
      await verify(page, fact)
      const unexpectedConsole = consoleErrors.filter(message => !/Failed to load resource: the server responded with a status of (?:401|503)/.test(message))
      results.push({ id, fact, consoleErrors, unexpectedConsole, pageErrors })
      await context.close()
    }

    await execute('root-to-login', page => unauthenticated(page), async page => {
      await page.goto(`${frontendOrigin}/`, { waitUntil: 'domcontentloaded' })
      await page.locator('.login-page').waitFor({ state: 'visible' })
      return new URL(page.url()).pathname + new URL(page.url()).search
    }, async (_page, fact) => { if (fact !== '/auth/login?redirect=/assistant') throw new Error(`Unexpected root redirect: ${fact}`) })

    await execute('protected-intended-return', async page => {
      let loggedIn = false
      await page.route(`${backendOrigin}/api/auth/context*`, route => loggedIn ? route.continue() : route.fulfill({ status: 401, headers: cors, body: '{"detail":"unauthenticated"}' }))
      await page.route(`${backendOrigin}/api/auth/login*`, async route => { loggedIn = true; await route.continue() })
    }, async page => {
      await page.goto(`${frontendOrigin}/results`, { waitUntil: 'domcontentloaded' })
      await page.locator('.login-page').waitFor({ state: 'visible' })
      const loginUrl = new URL(page.url()).pathname + new URL(page.url()).search
      await page.getByLabel('账号').fill('test-only')
      await page.locator('input[name="password"]').fill('test-only')
      await page.getByRole('button', { name: '登录', exact: true }).click()
      await page.waitForURL(url => ['/results', '/assistant'].includes(url.pathname), { timeout: 20_000 })
      await page.locator('#primary-workspace').waitFor({ state: 'visible', timeout: 20_000 })
      return { loginUrl, finalPath: new URL(page.url()).pathname }
    }, async (_page, fact) => { if (fact.loginUrl !== '/auth/login?redirect=/results' || fact.finalPath !== '/results') throw new Error(`Intended route was not restored: ${JSON.stringify(fact)}`) })

    for (const [id, status, expected] of [['invalid-login', 401, '账号或密码错误。'], ['service-error', 503, '暂时无法登录，请稍后重试。']]) {
      await execute(id, page => unauthenticated(page, status), async page => {
        await page.goto(`${frontendOrigin}/auth/login`, { waitUntil: 'domcontentloaded' })
        await page.locator('.login-page').waitFor({ state: 'visible' })
        await page.getByLabel('账号').fill('test-only')
        await page.locator('input[name="password"]').fill('test-only')
        await page.getByRole('button', { name: '登录', exact: true }).click()
        await page.getByText(expected, { exact: true }).waitFor({ state: 'visible' })
        return expected
      }, async (_page, fact) => { if (fact !== expected) throw new Error(`${id} copy mismatch`) })
    }

    await execute('session-expired', async () => {}, async page => {
      await page.goto(`${frontendOrigin}/assistant`, { waitUntil: 'domcontentloaded' })
      await page.locator('.assistant-page').waitFor({ state: 'visible', timeout: 20_000 })
      await page.evaluate(() => window.dispatchEvent(new CustomEvent('rice-agent:authentication-required')))
      await page.getByText('登录状态已过期', { exact: true }).waitFor({ state: 'visible' })
      return new URL(page.url()).pathname
    }, async (_page, fact) => { if (fact !== '/auth/login') throw new Error(`Expired route mismatch: ${fact}`) })

    await execute('unauthorized', async () => {}, async page => {
      await page.goto(`${frontendOrigin}/admin`, { waitUntil: 'domcontentloaded' })
      await page.getByText('暂无访问权限', { exact: true }).waitFor({ state: 'visible', timeout: 20_000 })
      return new URL(page.url()).pathname
    }, async (_page, fact) => { if (fact !== '/admin') throw new Error(`Unauthorized route mismatch: ${fact}`) }, { 'x-rice-visual-state': 'admin-unauthorized' })
  } finally {
    await browser.close()
  }

  const summary = {
    productionDistSmoke: true,
    routeRuntimeSmoke: true,
    scenarioCount: results.length,
    unexpectedConsoleErrorCount: results.reduce((sum, item) => sum + item.unexpectedConsole.length, 0),
    expectedTransportConsoleErrorCount: results.reduce((sum, item) => sum + item.consoleErrors.length - item.unexpectedConsole.length, 0),
    pageErrorCount: results.reduce((sum, item) => sum + item.pageErrors.length, 0),
  }
  if (summary.unexpectedConsoleErrorCount || summary.pageErrorCount) throw new Error(`Unexpected browser errors: ${JSON.stringify(summary)}`)
  await writeFile(path.join(outputRoot, 'ENTRY_PRODUCTION_DIST_SMOKE.json'), `${JSON.stringify({ summary, scenarios: results }, null, 2)}\n`, 'utf8')
  console.log(JSON.stringify(summary, null, 2))
}

try {
  await run()
} catch (error) {
  await mkdir(outputRoot, { recursive: true })
  await writeFile(path.join(outputRoot, 'ENTRY_PRODUCTION_DIST_SMOKE_FAILURE.json'), `${JSON.stringify({ error: error instanceof Error ? error.stack : String(error), logs: Object.fromEntries(processes.map(item => [item.label, item.logs()])) }, null, 2)}\n`, 'utf8')
  throw error
} finally {
  for (const item of processes.reverse()) item.child.kill('SIGTERM')
}
