/** V5 D accepted-scope gates only; intentionally excludes full P1-P9 regression. */
import { spawn } from 'node:child_process'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'

const frontendRoot = process.cwd()
const runtimeRoot = path.resolve('..', 'V5_VARIANT_D_FINALIZATION_runtime', 'runtime')
const shell = process.env.ComSpec || 'cmd.exe'
await mkdir(runtimeRoot, { recursive: true })

function run(command, args) {
  return new Promise(resolve => {
    const child = spawn(command, args, { cwd: frontendRoot, env: process.env, shell: false, windowsHide: true })
    child.stdout.setEncoding('utf8'); child.stderr.setEncoding('utf8')
    let stdout = ''; let stderr = ''
    child.stdout.on('data', chunk => { stdout += chunk }); child.stderr.on('data', chunk => { stderr += chunk })
    child.on('close', code => resolve({ command: [command, ...args].join(' '), code, stdout, stderr }))
  })
}

const jobs = {
  typecheck: run(shell, ['/d', '/s', '/c', 'npm run typecheck']),
  v5Targeted: run(process.execPath, ['--test', 'tests/v5-variant-d.test.mjs', 'tests/v5-variant-d-finalization.test.mjs', 'tests/v5-professional-tool-grammar.test.mjs']),
  affectedRegression: run(process.execPath, ['--test', 'tests/final-p5-professional-tools.test.mjs', 'tests/expert-health-mapping.test.mjs', 'tests/v2-p1-shell-navigation.test.mjs', 'tests/p7-cross-module-handoff.test.mjs']),
  m3mFailClosed: run(process.execPath, ['--test', 'tests/p5-1-unauthorized-m3m-final-fix.test.mjs', 'tests/v2-p6b-gis-result-canvas.test.mjs', 'tests/p7-2-agent-orchestration.test.mjs']),
  build: run(shell, ['/d', '/s', '/c', 'npm run build']),
}
const entries = await Promise.all(Object.entries(jobs).map(async ([name, promise]) => [name, await promise]))
const results = Object.fromEntries(entries)
const status = Object.fromEntries(entries.map(([name, result]) => [name, result.code === 0 ? 'PASS' : 'FAIL']))
const log = result => `${result.command}\nEXIT_CODE=${result.code}\n${result.stdout}${result.stderr}`
await Promise.all(entries.map(([name, result]) => writeFile(path.join(runtimeRoot, `${name}.txt`), log(result), 'utf8')))
await writeFile(path.join(runtimeRoot, 'gate-results.json'), `${JSON.stringify({ ...status, fullRegressionRun: false, canonicalIntegrationStarted: false, commands: Object.fromEntries(entries.map(([name, result]) => [name, result.command])) }, null, 2)}\n`, 'utf8')
for (const [name, value] of Object.entries(status)) console.log(`${name}=${value}`)
if (entries.some(([, result]) => result.code !== 0)) process.exitCode = 1
