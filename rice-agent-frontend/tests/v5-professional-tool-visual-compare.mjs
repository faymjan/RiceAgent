/** TEST ONLY: compare productionized grammar captures with the accepted V5 D evidence. */
import { readFile, readdir, writeFile } from 'node:fs/promises'
import path from 'node:path'
import { chromium } from 'playwright'

const acceptedRoot = path.resolve('..', 'V5_VARIANT_D_FINALIZATION_runtime', 'visual', 'screenshots')
const candidateRoot = path.resolve('..', 'V5_DESIGN_GRAMMAR_runtime', 'visual', 'screenshots')
const evidenceRoot = path.resolve('..', 'V5_DESIGN_GRAMMAR_runtime', 'runtime')
const files = (await readdir(candidateRoot)).filter(file => file.startsWith('V5_D_') && file.endsWith('.png')).sort()
const candidateManifest = JSON.parse(await readFile(path.join(candidateRoot, 'V5_D_SCREENSHOT_MANIFEST.json'), 'utf8'))
const browser = await chromium.launch({ headless: true })
const page = await browser.newPage()
const comparisons = []

try {
  for (const file of files) {
    const [accepted, candidate] = await Promise.all([
      readFile(path.join(acceptedRoot, file)),
      readFile(path.join(candidateRoot, file)),
    ])
    const metrics = await page.evaluate(async ([acceptedUrl, candidateUrl]) => {
      const load = source => new Promise((resolve, reject) => {
        const image = new Image()
        image.onload = () => resolve(image)
        image.onerror = reject
        image.src = source
      })
      const [acceptedImage, candidateImage] = await Promise.all([load(acceptedUrl), load(candidateUrl)])
      if (acceptedImage.width !== candidateImage.width || acceptedImage.height !== candidateImage.height) {
        return { sizeMismatch: true, accepted: [acceptedImage.width, acceptedImage.height], candidate: [candidateImage.width, candidateImage.height] }
      }
      const canvas = document.createElement('canvas')
      canvas.width = acceptedImage.width
      canvas.height = acceptedImage.height
      const context = canvas.getContext('2d')
      context.drawImage(acceptedImage, 0, 0)
      const acceptedPixels = context.getImageData(0, 0, canvas.width, canvas.height).data
      context.clearRect(0, 0, canvas.width, canvas.height)
      context.drawImage(candidateImage, 0, 0)
      const candidatePixels = context.getImageData(0, 0, canvas.width, canvas.height).data
      let changedPixels = 0
      let significantPixels = 0
      let maximumChannelDelta = 0
      let summedMaximumDelta = 0
      for (let offset = 0; offset < acceptedPixels.length; offset += 4) {
        const maximumDelta = Math.max(
          Math.abs(acceptedPixels[offset] - candidatePixels[offset]),
          Math.abs(acceptedPixels[offset + 1] - candidatePixels[offset + 1]),
          Math.abs(acceptedPixels[offset + 2] - candidatePixels[offset + 2]),
          Math.abs(acceptedPixels[offset + 3] - candidatePixels[offset + 3]),
        )
        if (maximumDelta > 0) {
          changedPixels += 1
          summedMaximumDelta += maximumDelta
          if (maximumDelta > 16) significantPixels += 1
          if (maximumDelta > maximumChannelDelta) maximumChannelDelta = maximumDelta
        }
      }
      const pixelCount = canvas.width * canvas.height
      return {
        sizeMismatch: false,
        pixelCount,
        changedPixels,
        changedPercent: Number((changedPixels / pixelCount * 100).toFixed(4)),
        significantPixels,
        significantPercent: Number((significantPixels / pixelCount * 100).toFixed(4)),
        meanMaximumDeltaAcrossChangedPixels: changedPixels ? Number((summedMaximumDelta / changedPixels).toFixed(3)) : 0,
        maximumChannelDelta,
      }
    }, [`data:image/png;base64,${accepted.toString('base64')}`, `data:image/png;base64,${candidate.toString('base64')}`])
    comparisons.push({ file, ...metrics })
  }
} finally {
  await browser.close()
}

const candidateAuditsPass = candidateManifest.scenarios.every(scenario => scenario.pass)
const material = comparisons.some(comparison => comparison.sizeMismatch || comparison.significantPercent > 2)
const changed = comparisons.some(comparison => comparison.changedPixels > 0)
const result = {
  acceptedEvidence: acceptedRoot,
  candidateEvidence: candidateRoot,
  comparedFiles: comparisons.length,
  architecturePreserved: candidateAuditsPass,
  visualDrift: material ? 'MATERIAL' : changed ? 'NON_MATERIAL' : 'NONE',
  materialThreshold: 'size mismatch or more than 2% of pixels with maximum channel delta above 16',
  comparisons,
}
await writeFile(path.join(evidenceRoot, 'visual-preservation.json'), `${JSON.stringify(result, null, 2)}\n`, 'utf8')
console.log(`V5_D_RGB_ARCHITECTURE_PRESERVED=${result.architecturePreserved}`)
console.log(`V5_D_RGB_VISUAL_DRIFT=${result.visualDrift}`)
if (!candidateAuditsPass || material) process.exitCode = 1
