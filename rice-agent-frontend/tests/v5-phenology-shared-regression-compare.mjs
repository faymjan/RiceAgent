/** TEST ONLY: pixel comparison against accepted RGB, M3M, and Cultivation evidence. */
import { readFile, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const artifactRoot = process.env.V5_PHENOLOGY_ARTIFACT_ROOT
  ? path.resolve(process.env.V5_PHENOLOGY_ARTIFACT_ROOT)
  : path.resolve('..', 'V5_PHENOLOGY_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1')
const acceptedM3mRoot = path.resolve('..', 'V5_M3M_FLAGSHIP_FINALIZATION_runtime', 'ITERATION_1', 'visual', 'screenshots')
const acceptedCultivationRoot = path.resolve('..', 'V5_PHENOLOGY_FLAGSHIP_runtime', 'ITERATION_1', 'regression', 'cultivation', 'visual', 'screenshots')
const candidateM3mRoot = path.join(artifactRoot, 'regression', 'visual', 'screenshots')
const candidateCultivationRoot = path.join(artifactRoot, 'regression', 'cultivation', 'visual', 'screenshots')
const output = path.join(artifactRoot, 'runtime', 'PHENOLOGY_SHARED_VISUAL_REGRESSION.json')

const m3mFiles = [
  'V5_M3M_FINAL_AUTO_1920.png', 'V5_M3M_FINAL_AUTO_1440.png', 'V5_M3M_FINAL_AUTO_390.png',
  'V5_M3M_FINAL_USER_RANGE_1440.png', 'V5_M3M_FINAL_USER_RANGE_390.png',
  'V5_M3M_FINAL_USER_RANGE_INVALID_1440.png', 'V5_M3M_FINAL_USER_RANGE_INVALID_390.png',
]
const rgbFiles = [
  'V5_M3M_FINAL_RGB_READY_AUTO_1920.png', 'V5_M3M_FINAL_RGB_READY_AUTO_1440.png', 'V5_M3M_FINAL_RGB_READY_AUTO_390.png',
  'V5_M3M_FINAL_RGB_USER_RANGE_1440.png', 'V5_M3M_FINAL_RGB_USER_RANGE_390.png',
  'V5_M3M_FINAL_RGB_INVALID_1440.png', 'V5_M3M_FINAL_RGB_INVALID_390.png',
]
const cultivationFiles = [
  'V5_CULTIVATION_FINAL_READY_1920.png', 'V5_CULTIVATION_FINAL_READY_1440.png', 'V5_CULTIVATION_FINAL_READY_390.png',
  'V5_CULTIVATION_FINAL_BLOCKED_SERVICE_1440.png', 'V5_CULTIVATION_FINAL_BLOCKED_SERVICE_390.png',
  'V5_CULTIVATION_FINAL_RUNNING_1440.png', 'V5_CULTIVATION_FINAL_RUNNING_390.png',
  'V5_CULTIVATION_FINAL_RESULT_1440.png', 'V5_CULTIVATION_FINAL_RESULT_390.png',
  'V5_CULTIVATION_FINAL_MISSING_SCOPE_1440.png', 'V5_CULTIVATION_FINAL_MISSING_SCOPE_390.png',
]
const files = [
  ...m3mFiles.map(file => ({ family: 'M3M', file, acceptedRoot: acceptedM3mRoot, candidateRoot: candidateM3mRoot })),
  ...rgbFiles.map(file => ({ family: 'RGB', file, acceptedRoot: acceptedM3mRoot, candidateRoot: candidateM3mRoot })),
  ...cultivationFiles.map(file => ({ family: 'CULTIVATION', file, acceptedRoot: acceptedCultivationRoot, candidateRoot: candidateCultivationRoot })),
]

const browser = await chromium.launch({ headless: true })
const page = await browser.newPage()
const comparisons = []
try {
  for (const item of files) {
    const [accepted, candidate] = await Promise.all([readFile(path.join(item.acceptedRoot, item.file)), readFile(path.join(item.candidateRoot, item.file))])
    const metrics = await page.evaluate(async ([acceptedUrl, candidateUrl]) => {
      const load = source => new Promise((resolve, reject) => { const image = new Image(); image.onload = () => resolve(image); image.onerror = reject; image.src = source })
      const [a, b] = await Promise.all([load(acceptedUrl), load(candidateUrl)])
      if (a.width !== b.width || a.height !== b.height) return { sizeMismatch: true, accepted: [a.width, a.height], candidate: [b.width, b.height] }
      const canvas = document.createElement('canvas')
      canvas.width = a.width; canvas.height = a.height
      const context = canvas.getContext('2d', { willReadFrequently: true })
      context.drawImage(a, 0, 0)
      const first = context.getImageData(0, 0, canvas.width, canvas.height).data
      context.clearRect(0, 0, canvas.width, canvas.height); context.drawImage(b, 0, 0)
      const second = context.getImageData(0, 0, canvas.width, canvas.height).data
      let changed = 0; let significant = 0
      for (let index = 0; index < first.length; index += 4) {
        const delta = Math.max(Math.abs(first[index] - second[index]), Math.abs(first[index + 1] - second[index + 1]), Math.abs(first[index + 2] - second[index + 2]))
        if (delta > 0) changed += 1
        if (delta > 16) significant += 1
      }
      const count = canvas.width * canvas.height
      return { sizeMismatch: false, changedPercent: Number((changed / count * 100).toFixed(4)), significantPercent: Number((significant / count * 100).toFixed(4)) }
    }, [`data:image/png;base64,${accepted.toString('base64')}`, `data:image/png;base64,${candidate.toString('base64')}`])
    comparisons.push({ family: item.family, file: item.file, ...metrics })
  }
} finally { await page.close(); await browser.close() }

const summarize = family => {
  const matches = comparisons.filter(item => item.family === family)
  const material = matches.some(item => item.sizeMismatch || item.significantPercent > 2)
  const changed = matches.some(item => item.changedPercent > 0)
  return material ? 'MATERIAL' : changed ? 'NON_MATERIAL' : 'NONE'
}
const result = {
  threshold: 'size mismatch or >2% pixels with max channel delta >16',
  RGB_VISUAL_REGRESSION: summarize('RGB'),
  M3M_VISUAL_REGRESSION: summarize('M3M'),
  CULTIVATION_VISUAL_REGRESSION: summarize('CULTIVATION'),
  comparisons,
}
await writeFile(output, `${JSON.stringify(result, null, 2)}\n`, 'utf8')
for (const family of ['RGB', 'M3M', 'CULTIVATION']) console.log(`${family}_VISUAL_REGRESSION=${result[`${family}_VISUAL_REGRESSION`]}`)
if (['RGB', 'M3M', 'CULTIVATION'].some(family => result[`${family}_VISUAL_REGRESSION`] === 'MATERIAL')) process.exitCode = 1
