type DisplayRecord = object | null | undefined

function cleanText(value: unknown): string {
  if (value === null || value === undefined) return ''
  return String(value).trim()
}

function firstText(record: DisplayRecord, keys: string[]): string {
  if (!record) return ''
  const values = record as Record<string, unknown>
  for (const key of keys) {
    const value = cleanText(values[key])
    if (value) return value
  }
  return ''
}

function recordValue(record: DisplayRecord, key: string): unknown {
  if (!record) return undefined
  return (record as Record<string, unknown>)[key]
}

export function displayTraceValue(value: unknown): string {
  return cleanText(value) || '-'
}

export function shouldShowTraceValue(value: unknown): boolean {
  return Boolean(cleanText(value))
}

export function displayFarmLabel(record: DisplayRecord): string {
  return firstText(record, ['farm_name', 'farmName', 'name']) || (cleanText(recordValue(record, 'farm_id')) ? '已关联农场' : '未关联农场')
}

export function displayFieldLabel(record: DisplayRecord): string {
  return firstText(record, ['field_name', 'fieldName', 'name']) || (cleanText(recordValue(record, 'field_id')) ? '已关联田块' : '未关联田块')
}

export function displaySeasonLabel(record: DisplayRecord): string {
  return firstText(record, ['season_name', 'seasonName', 'season_label', 'year']) || (cleanText(recordValue(record, 'season_id')) ? '已关联种植季' : '未关联种植季')
}

export function displayTrustedResultLabel(resultId: unknown): string {
  return cleanText(resultId) ? '已绑定可信分析结果' : '未绑定可信分析结果'
}

export function productizeTaskStatus(status: unknown): string {
  const labels: Record<string, string> = {
    queued: '分析任务已创建',
    waiting_for_algorithm: '等待算法结果',
    running: '分析处理中',
    finished: '等待结果登记',
    success: '分析成功',
    result_ingested: '分析结果已接收',
    error: '分析失败',
    failed: '分析失败',
    cancelled: '任务已取消',
    unknown: '状态未知',
  }
  return labels[cleanText(status)] || '状态未知'
}

export function productizeResultSafetyLabel(numericResultAllowed: unknown): string {
  return numericResultAllowed === true ? '允许受控数值解释' : '仅限解释性分析，需人工复核'
}
