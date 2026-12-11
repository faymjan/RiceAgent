import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'
import test from 'node:test'

const read = path => readFile(path, 'utf8')
const visibleTemplate = source => source.split('<script')[0].replace(/<[^>]+>/g, ' ').replace(/\{\{[\s\S]*?\}\}/g, ' ')

test('P5.1 maps workspace authorization failure to approved product copy without raw transport or English domain objects', async () => {
  const source = await read('src/stores/workspace.ts')
  assert.match(source, /当前账号没有查看所选生产范围的权限。请返回并选择有权限的生产范围。/)
  assert.doesNotMatch(source, /'403：当前账号无权访问此 Farm \/ Field \/ Season。'/)
})

test('P5.1 Professional Tool renders a safe authorization boundary and never forwards raw workspace copy directly', async () => {
  const page = await read('src/presentation/pages/expert/ProfessionalToolPage.vue')
  assert.match(page, /title="当前生产范围不可访问"|workspaceErrorTitle/)
  assert.match(page, /workspaceErrorTitle/)
  assert.doesNotMatch(visibleTemplate(page), /403|Farm \/ Field \/ Season|Forbidden|Unauthorized|endpoint|API|permission scope|backend/i)
})

test('P5.1 M3M unresolved mapping promotes blocked readiness above service health', async () => {
  const page = await read('src/presentation/pages/expert/ProfessionalToolPage.vue')
  const header = await read('src/presentation/components/expert/ToolHeader.vue')
  assert.match(page, /key === 'multispectral'[\s\S]*需要确认波段信息[\s\S]*当前不能执行分析/)
  assert.match(header, /data-readiness-priority="blocked \? 'blocked' : 'ready'"/)
  assert.match(header, /tool-header__service-health/)
  assert.match(header, /AppStatus :state="blocked \? 'warning' : 'success'"/)
})

test('P5.1 M3M keeps the hard fail-closed action boundary and dose modes unchanged', async () => {
  const submit = await read('src/presentation/components/expert/SubmitArea.vue')
  const parameters = await read('src/presentation/components/expert/StandardParameters.vue')
  assert.match(submit, /v-if="canSubmit"/)
  assert.doesNotMatch(visibleTemplate(submit), /强制执行|继续执行|RGB 回退|管理员覆盖/)
  assert.match(parameters, /自动[\s\S]*自定义范围[\s\S]*kg\/亩/)
})
