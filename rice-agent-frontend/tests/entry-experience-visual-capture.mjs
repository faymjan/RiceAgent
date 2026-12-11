/**
 * TEST ONLY: deterministic entry/auth visual and accessibility capture.
 * Uses the real App/auth components and the existing authenticated fixture backend.
 */
import { spawn } from 'node:child_process'
import { createHash } from 'node:crypto'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'
import { chromium } from 'playwright'

const stage = process.env.ENTRY_CAPTURE_STAGE === 'final' ? 'final' : 'baseline'
const frontendOrigin = 'http://127.0.0.1:58240'
const backendOrigin = 'http://127.0.0.1:58211'
const outputRoot = path.resolve('..', 'entry_experience_runtime', stage)
const screenshotRoot = path.join(outputRoot, 'screenshots')
const processes = []

const scenarios = [
  { id: 'root-entry', route: '/', state: 'logged-out', width: 1440 },
  { id: 'login', route: '/auth/login', state: 'logged-out', width: 1440 },
  { id: 'login', route: '/auth/login', state: 'logged-out', width: 390 },
  { id: 'auth-error', route: '/auth/login', state: 'service-error', width: 1440 },
  { id: 'auth-error', route: '/auth/login', state: 'service-error', width: 390 },
  { id: 'invalid-credentials', route: '/auth/login', state: 'invalid-credentials', width: 1440 },
  { id: 'session-expired', route: '/assistant', state: 'session-expired', width: 1440 },
  { id: 'session-expired', route: '/assistant', state: 'session-expired', width: 390 },
  { id: 'auth-loading', route: '/assistant', state: 'restoring', width: 1440 },
  { id: 'unauthorized', route: '/admin', state: 'unauthorized', width: 1440 },
  { id: 'unauthorized', route: '/admin', state: 'unauthorized', width: 390 },
  { id: 'assistant-continuity', route: '/assistant', state: 'authenticated', width: 1440 },
]

function launch(command, args, label, environment = {}) {
  const child = spawn(command, args, {
    cwd: process.cwd(),
    env: { ...process.env, ...environment },
    stdio: ['ignore', 'pipe', 'pipe'],
    windowsHide: true,
  })
  child.stdout.setEncoding('utf8')
  child.stderr.setEncoding('utf8')
  let stdout = ''
  let stderr = ''
  child.stdout.on('data', chunk => { stdout += chunk })
  child.stderr.on('data', chunk => { stderr += chunk })
  processes.push({ child, label, logs: () => ({ stdout, stderr }) })
}

async function waitFor(url, timeoutMs = 30_000) {
  const deadline = Date.now() + timeoutMs
  let lastError = ''
  while (Date.now() < deadline) {
    try {
      const response = await fetch(url)
      if (response.ok) return
      lastError = `${response.status} ${response.statusText}`
    } catch (error) {
      lastError = error instanceof Error ? error.message : String(error)
    }
    await new Promise(resolve => setTimeout(resolve, 200))
  }
  throw new Error(`Timed out waiting for ${url}: ${lastError}`)
}

const corsHeaders = {
  'access-control-allow-origin': frontendOrigin,
  'access-control-allow-credentials': 'true',
  'content-type': 'application/json; charset=utf-8',
  'cache-control': 'no-store',
}

async function useLoggedOutBackend(page, loginStatus = null) {
  await page.route(`${backendOrigin}/api/auth/context*`, route => route.fulfill({
    status: 401,
    headers: corsHeaders,
    body: JSON.stringify({ detail: 'test-only unauthenticated fixture' }),
  }))
  if (loginStatus !== null) {
    await page.route(`${backendOrigin}/api/auth/login*`, async route => {
      if (route.request().method() === 'OPTIONS') {
        await route.fulfill({ status: 204, headers: { ...corsHeaders, 'access-control-allow-methods': 'POST,OPTIONS', 'access-control-allow-headers': 'Content-Type' }, body: '' })
        return
      }
      await route.fulfill({
        status: loginStatus,
        headers: corsHeaders,
        body: JSON.stringify({ detail: loginStatus === 401 ? 'invalid credentials' : 'upstream unavailable' }),
      })
    })
  }
}

async function auditPage(page, width) {
  return page.evaluate(({ mobile }) => {
    const visible = element => {
      const style = getComputedStyle(element)
      const rect = element.getBoundingClientRect()
      return style.visibility !== 'hidden' && style.display !== 'none' && rect.width > 0 && rect.height > 0
    }
    const controls = [...document.querySelectorAll('button, input, select, textarea, a[href]')].filter(visible)
    const missingLabels = controls.filter(element => {
      const nativeLabel = 'labels' in element && Boolean(element.labels?.length)
      const name = (element.getAttribute('aria-label') || element.getAttribute('title') || element.textContent || '').trim()
      return !nativeLabel && !name
    }).map(element => element.outerHTML.slice(0, 220))
    const smallTouchTargets = mobile ? controls.filter(element => {
      const rect = element.getBoundingClientRect()
      return rect.width < 44 || rect.height < 44
    }).map(element => {
      const rect = element.getBoundingClientRect()
      return { tag: element.tagName, name: element.getAttribute('aria-label') || element.textContent?.trim() || '', width: Math.round(rect.width), height: Math.round(rect.height) }
    }) : []
    const text = document.body.innerText
    return {
      pathname: location.pathname,
      search: location.search,
      title: document.title,
      horizontalOverflow: document.documentElement.scrollWidth > document.documentElement.clientWidth + 1,
      missingLabels,
      smallTouchTargets,
      rawAuthErrorMatches: text.match(/\b(?:401|403)\b|Unauthorized|Forbidden|Network Error|AxiosError|stack trace/gi) || [],
      bodyText: text,
    }
  }, { mobile: width <= 390 })
}

function screenshotName(scenario) {
  const names = stage === 'final' ? {
    'login-1440': 'ENTRY_LOGIN_1440.png',
    'login-390': 'ENTRY_LOGIN_390.png',
    'auth-error-1440': 'ENTRY_AUTH_ERROR_1440.png',
    'auth-error-390': 'ENTRY_AUTH_ERROR_390.png',
    'unauthorized-1440': 'ENTRY_UNAUTHORIZED_1440.png',
    'unauthorized-390': 'ENTRY_UNAUTHORIZED_390.png',
  } : {}
  return names[`${scenario.id}-${scenario.width}`] || `ENTRY_${stage.toUpperCase()}_${scenario.id.replaceAll('-', '_').toUpperCase()}_${scenario.width}.png`
}

async function run() {
  await mkdir(screenshotRoot, { recursive: true })
  launch(process.execPath, ['tests/fixtures/final-ui-visual-fixture-backend.mjs'], 'fixture-backend')
  await waitFor(`${backendOrigin}/__fixture/health`)
  launch(process.execPath, ['node_modules/vite/bin/vite.js', '--config', 'tests/fixtures/vite-final-ui-visual.config.mjs'], 'vite')
  await waitFor(frontendOrigin)

  const browser = await chromium.launch({ headless: true })
  const results = []
  try {
    for (const scenario of scenarios) {
      const height = scenario.width <= 390 ? 844 : 900
      const context = await browser.newContext({
        viewport: { width: scenario.width, height },
        locale: 'zh-CN',
        colorScheme: 'light',
        reducedMotion: 'reduce',
        extraHTTPHeaders: scenario.state === 'unauthorized' ? { 'x-rice-visual-state': 'admin-unauthorized' } : {},
      })
      const page = await context.newPage()
      const consoleErrors = []
      const pageErrors = []
      page.on('console', message => { if (message.type() === 'error') consoleErrors.push(message.text()) })
      page.on('pageerror', error => pageErrors.push(error.message))

      if (['logged-out', 'service-error', 'invalid-credentials'].includes(scenario.state)) {
        await useLoggedOutBackend(page, scenario.state === 'service-error' ? 503 : scenario.state === 'invalid-credentials' ? 401 : null)
      }
      if (scenario.state === 'restoring') {
        await page.route(`${backendOrigin}/api/auth/context*`, async route => {
          await new Promise(resolve => setTimeout(resolve, 10_000))
          await route.abort()
        })
      }

      await page.goto(`${frontendOrigin}${scenario.route}`, { waitUntil: 'domcontentloaded' })

      if (scenario.state === 'authenticated' || scenario.state === 'session-expired') {
        await page.locator('.assistant-page').waitFor({ state: 'visible', timeout: 20_000 })
      } else if (scenario.state === 'unauthorized') {
        await page.locator('.access-denied').waitFor({ state: 'visible', timeout: 20_000 })
      } else if (scenario.state === 'restoring') {
        await page.locator('.session-restoring').waitFor({ state: 'visible', timeout: 5_000 })
      } else {
        await page.locator('.login-page').waitFor({ state: 'visible', timeout: 10_000 })
      }

      if (scenario.state === 'service-error' || scenario.state === 'invalid-credentials') {
        await page.getByLabel('账号').fill('review-user')
        await page.locator('input[name="password"]').fill('review-password')
        await page.getByRole('button', { name: '登录', exact: true }).click()
        await page.waitForTimeout(350)
      }
      if (scenario.state === 'session-expired') {
        await page.evaluate(() => window.dispatchEvent(new CustomEvent('rice-agent:authentication-required')))
        await page.locator('.login-page').waitFor({ state: 'visible', timeout: 10_000 })
      }

      await page.evaluate(() => document.fonts.ready)
      await page.evaluate(() => new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))))
      if (scenario.state !== 'restoring') {
        await page.evaluate(() => {
          if (document.activeElement instanceof HTMLElement && document.activeElement !== document.body) document.activeElement.blur()
        })
      }
      const audit = await auditPage(page, scenario.width)
      const file = screenshotName(scenario)
      const pixels = await page.screenshot({ path: path.join(screenshotRoot, file), animations: 'disabled' })
      results.push({
        ...scenario,
        viewport: { width: scenario.width, height },
        screenshot: file,
        screenshotSha256: createHash('sha256').update(pixels).digest('hex'),
        consoleErrors,
        pageErrors,
        audit,
      })
      await context.close()
    }
  } finally {
    await browser.close()
  }

  const summary = {
    stage,
    scenarioCount: results.length,
    consoleErrorCount: results.reduce((sum, item) => sum + item.consoleErrors.length, 0),
    expectedTransportConsoleErrorCount: results.reduce((sum, item) => sum + item.consoleErrors.filter(message => /Failed to load resource: the server responded with a status of (?:401|503)/.test(message)).length, 0),
    unexpectedConsoleErrorCount: results.reduce((sum, item) => sum + item.consoleErrors.filter(message => !/Failed to load resource: the server responded with a status of (?:401|503)/.test(message)).length, 0),
    pageErrorCount: results.reduce((sum, item) => sum + item.pageErrors.length, 0),
    horizontalOverflowCount: results.filter(item => item.audit.horizontalOverflow).length,
    missingLabelCount: results.reduce((sum, item) => sum + item.audit.missingLabels.length, 0),
    smallTouchTargetCount: results.reduce((sum, item) => sum + item.audit.smallTouchTargets.length, 0),
    rawAuthErrorCount: results.reduce((sum, item) => sum + item.audit.rawAuthErrorMatches.length, 0),
  }
  await writeFile(path.join(outputRoot, 'ENTRY_CAPTURE_MANIFEST.json'), `${JSON.stringify({ summary, scenarios: results }, null, 2)}\n`, 'utf8')
  console.log(JSON.stringify(summary, null, 2))
}

try {
  await run()
} catch (error) {
  await mkdir(outputRoot, { recursive: true })
  await writeFile(path.join(outputRoot, 'ENTRY_CAPTURE_FAILURE.json'), `${JSON.stringify({
    error: error instanceof Error ? error.stack : String(error),
    logs: Object.fromEntries(processes.map(item => [item.label, item.logs()])),
  }, null, 2)}\n`, 'utf8')
  throw error
} finally {
  for (const item of processes.reverse()) item.child.kill('SIGTERM')
}
