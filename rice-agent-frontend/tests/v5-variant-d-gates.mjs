/** V5 Variant D minimum gate runner and evidence writer. */
import { spawn } from 'node:child_process'
import { mkdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import process from 'node:process'

const frontendRoot = process.cwd()
const repoRoot = path.resolve('..')
const outputRoot = path.join(repoRoot, 'V5_VARIANT_D_runtime', 'runtime')
const commandShell = process.env.ComSpec || 'cmd.exe'
await mkdir(outputRoot, { recursive: true })

function run(command, args, cwd) {
  return new Promise(resolve => {
    const child = spawn(command, args, { cwd, env: process.env, shell: false, windowsHide: true })
    child.stdout.setEncoding('utf8'); child.stderr.setEncoding('utf8')
    let stdout = ''; let stderr = ''
    child.stdout.on('data', chunk => { stdout += chunk }); child.stderr.on('data', chunk => { stderr += chunk })
    child.on('close', code => resolve({ command: [command, ...args].join(' '), code, stdout, stderr }))
  })
}

const status = await run('git', ['status', '--short'], repoRoot)
const diff = await run('git', ['diff', '--',
  'rice-agent-frontend/src/presentation/pages/expert/ProfessionalToolPage.vue',
  'rice-agent-frontend/src/presentation/components/expert/InputAssetSelector.vue',
  'rice-agent-frontend/src/presentation/components/expert/StandardParameters.vue',
  'rice-agent-frontend/src/presentation/components/expert/SubmitArea.vue',
  'rice-agent-frontend/tests/fixtures/p5-visual-harness.ts',
], repoRoot)
const typecheck = await run(commandShell, ['/d', '/s', '/c', 'npm run typecheck'], frontendRoot)
const targeted = await run(process.execPath, ['--test', 'tests/v5-variant-d.test.mjs', 'tests/final-p5-professional-tools.test.mjs', 'tests/expert-health-mapping.test.mjs'], frontendRoot)
const build = await run(commandShell, ['/d', '/s', '/c', 'npm run build'], frontendRoot)

const textLog = result => `${result.command}\nEXIT_CODE=${result.code}\n${result.stdout}${result.stderr}`
await Promise.all([
  writeFile(path.join(outputRoot, 'git-status.txt'), textLog(status), 'utf8'),
  writeFile(path.join(outputRoot, 'git-diff.txt'), textLog(diff), 'utf8'),
  writeFile(path.join(outputRoot, 'typecheck.txt'), textLog(typecheck), 'utf8'),
  writeFile(path.join(outputRoot, 'targeted-tests.txt'), textLog(targeted), 'utf8'),
  writeFile(path.join(outputRoot, 'build.txt'), textLog(build), 'utf8'),
  writeFile(path.join(outputRoot, 'gate-results.json'), `${JSON.stringify({
    typecheck: typecheck.code === 0 ? 'PASS' : 'FAIL',
    targetedTests: targeted.code === 0 ? 'PASS' : 'FAIL',
    build: build.code === 0 ? 'PASS' : 'FAIL',
    fullRegressionRun: false,
    commands: { typecheck: typecheck.command, targeted: targeted.command, build: build.command },
  }, null, 2)}\n`, 'utf8'),
])
console.log(`TYPECHECK=${typecheck.code === 0 ? 'PASS' : 'FAIL'}`)
console.log(`V5_VARIANT_D_TARGETED_TESTS=${targeted.code === 0 ? 'PASS' : 'FAIL'}`)
console.log(`BUILD=${build.code === 0 ? 'PASS' : 'FAIL'}`)
if (typecheck.code || targeted.code || build.code) process.exitCode = 1
