import type { ResultPresentationKind } from '@/domain/result'

const NORMALIZED_LABELS: Record<string, { result: string; task: string; source: string; kind: ResultPresentationKind }> = {
  cultivation: { result: '栽培方案', task: '栽培方案任务', source: '栽培方案分析', kind: 'cultivation' },
  cultivation_plan: { result: '栽培方案', task: '栽培方案任务', source: '栽培方案分析', kind: 'cultivation' },
  'cultivation-plan': { result: '栽培方案', task: '栽培方案任务', source: '栽培方案分析', kind: 'cultivation' },
  phenology: { result: '生育期结果', task: '生育期分析任务', source: '生育期分析', kind: 'phenology' },
  rice_phenology: { result: '生育期结果', task: '生育期分析任务', source: '生育期分析', kind: 'phenology' },
  'rice-phenology': { result: '生育期结果', task: '生育期分析任务', source: '生育期分析', kind: 'phenology' },
  rgb_fertilization: { result: 'RGB 追肥处方', task: 'RGB 追肥分析任务', source: 'RGB 追肥分析', kind: 'fertilizer' },
  rgb_fertilizer_prescription: { result: 'RGB 追肥处方', task: 'RGB 追肥分析任务', source: 'RGB 追肥分析', kind: 'fertilizer' },
  'rgb-fertilizer': { result: 'RGB 追肥处方', task: 'RGB 追肥分析任务', source: 'RGB 追肥分析', kind: 'fertilizer' },
  multispectral_fertilization: { result: '多光谱追肥处方', task: '多光谱追肥分析任务', source: '多光谱追肥分析', kind: 'fertilizer' },
  uav_multispectral_fertilizer_prescription: { result: '多光谱追肥处方', task: '多光谱追肥分析任务', source: '多光谱追肥分析', kind: 'fertilizer' },
  'uav-multispectral-fertilizer': { result: '多光谱追肥处方', task: '多光谱追肥分析任务', source: '多光谱追肥分析', kind: 'fertilizer' },
  satellite_fertilization: { result: '卫星追肥处方', task: '卫星追肥分析任务', source: '卫星追肥分析', kind: 'fertilizer' },
  satellite_fertilizer_prescription: { result: '卫星追肥处方', task: '卫星追肥分析任务', source: '卫星追肥分析', kind: 'fertilizer' },
  'satellite-fertilizer': { result: '卫星追肥处方', task: '卫星追肥分析任务', source: '卫星追肥分析', kind: 'fertilizer' },
}

export function algorithmPresentation(value: unknown) {
  const key = String(value || '').trim().toLowerCase()
  return NORMALIZED_LABELS[key] ?? { result: '农业分析结果', task: '农业分析任务', source: '农业专业分析', kind: 'other' as const }
}
