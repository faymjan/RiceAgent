import type { ResultPresentation } from './result'
import type { AssetPresentation } from './asset'

export interface FieldCardPresentation {
  fieldId: string
  farmId: string
  name: string
  areaLabel: string
  seasonLabel: string
  seasonCount: number
}

export interface FarmGroupPresentation {
  farmId: string
  name: string
  fields: FieldCardPresentation[]
}

export interface FieldAssetPresentation extends AssetPresentation {
  typeLabel: string
  category: 'imagery' | 'other'
}

export interface FieldSoilMetricPresentation { label: string; value: string; unit: string }

export interface FieldSoilPresentation {
  scopeLabel: string
  sampleCount: number
  metrics: FieldSoilMetricPresentation[]
  latestSampleDate: string
}

export interface ProductionRecordPresentation {
  recordKey: string
  kind: 'operation' | 'fertilizer'
  kindLabel: string
  title: string
  date: string
  detail: string
  unitText: string
}

export interface AuthorizedFieldPresentation {
  fieldId: string
  farmId: string
  name: string
  farmName: string
  areaLabel: string
  seasonLabel: string
  seasonCount: number
  assets: FieldAssetPresentation[]
  soil: FieldSoilPresentation
  records: ProductionRecordPresentation[]
  results: ResultPresentation[]
}
