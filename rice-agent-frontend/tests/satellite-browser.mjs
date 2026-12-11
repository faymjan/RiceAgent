import {createServer} from 'vite'
import {chromium} from 'playwright'
import {mkdir,writeFile,readFile} from 'node:fs/promises'
import assert from 'node:assert/strict'
const output=process.env.SATELLITE_VISUAL_OUTPUT;if(!output)throw Error('SATELLITE_VISUAL_OUTPUT required')
await mkdir(output,{recursive:true})
process.env.VITE_API_BASE_URL='http://127.0.0.1:64949'
const vite=await createServer({server:{host:'127.0.0.1',port:58196,strictPort:true},logLevel:'error'});await vite.listen()
const browser=await chromium.launch({headless:true});const report=[]
try{
 for(const width of [1920,1440,1024,768,390]){
  const context=await browser.newContext({viewport:{width,height:1000},deviceScaleFactor:1})
  const login=await context.request.post('http://127.0.0.1:64949/api/auth/login',{data:{identifier:'sat-test-owner',password:'CONTROLLED_TEST_LOGIN_ONLY_08'}});assert.equal(login.status(),200)
  const page=await context.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message))
  // Avoid additional provider traffic in visual acceptance. Basemap is decorative.
  await page.route('**/*.tile.openstreetmap.org/**',route=>route.abort())
  await page.goto('http://127.0.0.1:58196/expert/satellite');await page.getByTestId('satellite-workspace').waitFor()
  await page.screenshot({path:`${output}/auto-ready-${width}.png`,fullPage:true})
  await page.getByRole('button',{name:'上传 / 已有影像',exact:true}).click()
  await page.getByLabel('基地',{exact:true}).selectOption('sat-test-farm')
  await page.getByLabel('季节',{exact:true}).selectOption('sat-test-season')
  await page.getByLabel('关联田块',{exact:true}).selectOption('sat-test-field')
  const assets=await (await context.request.get('http://127.0.0.1:64949/api/imagery/assets')).json()
  await page.getByLabel('已有影像',{exact:true}).selectOption(assets.assets[0].asset_id)
  // Read existing binding and preview without changing its file_id/fingerprint.
  const binding=JSON.parse(await readFile(process.env.SATELLITE_RUNTIME_ROOT+'/upload-binding.json','utf8'))
  await page.route('**/satellite/assets/*/prepare?refresh=true',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(binding)}))
  await page.getByRole('button',{name:'读取波段与预览',exact:true}).click();await page.getByText(/3 波段/).waitFor()
  const map=page.locator('.sat-map');await page.getByRole('button',{name:'绘制矩形',exact:true}).click();const box=await map.boundingBox();assert.ok(box&&box.width>200)
  await page.mouse.move(box.x+box.width*.35,box.y+box.height*.35);await page.mouse.down();await page.mouse.move(box.x+box.width*.60,box.y+box.height*.60);await page.mouse.up()
  await page.getByText('AOI 已选择 · EPSG:4326',{exact:false}).waitFor()
  await page.screenshot({path:`${output}/upload-ready-${width}.png`,fullPage:true})
  const outcome=JSON.parse(await readFile(process.env.SATELLITE_RUNTIME_ROOT+'/upload-final-outcome.json','utf8')).outcome
  await page.goto('http://127.0.0.1:58196/expert/satellite?task='+outcome.task_id);await page.getByTestId('satellite-result').waitFor();await page.locator('[data-overlay-state=ready]').waitFor()
  await page.screenshot({path:`${output}/quantitative-real-${width}.png`,fullPage:true})
  const overflow=await page.evaluate(()=>document.documentElement.scrollWidth>innerWidth+1);assert.equal(overflow,false)
  assert.equal(await page.getByRole('button',{name:/取消/}).count(),0)
  report.push({width,actual_result:outcome.result_id,aoi_drawing:true,overflow,errors})
  assert.deepEqual(errors,[])
  await context.close()
 }
 await writeFile(`${output}/browser-report.json`,JSON.stringify(report,null,2))
}finally{await browser.close();await vite.close()}
