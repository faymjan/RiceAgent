export type SpatialTransport = 'COG_RANGE' | 'PREVIEW' | 'TILE' | 'GEOJSON' | 'ARTIFACT_ONLY'

export type SpatialResultType = 'rgb' | 'multispectral' | 'satellite' | 'none'

export type SpatialFallbackReason =
  | 'RESULT_UNREADABLE'
  | 'ARTIFACT_UNAUTHORIZED'
  | 'ARTIFACT_NOT_RENDERABLE'
  | 'CRS_UNKNOWN'
  | 'EXTENT_UNKNOWN'
  | 'LEGEND_MISSING'
  | 'ARTIFACT_TOO_LARGE'
  | 'RANGE_LOAD_FAILED'
  | 'M3M_BAND_UNRESOLVED'
  | 'SATELLITE_FIXTURE_UNAVAILABLE'

export interface SpatialExtent {
  minX: number
  minY: number
  maxX: number
  maxY: number
}

export interface SpatialLegendEntry {
  label: string
  value?: number | string | null
  minValue?: number | null
  maxValue?: number | null
  unit?: string | null
  displayColor?: string | null
  semanticRole: string
}

export interface SpatialLegend {
  source: string
  kind: 'CATEGORICAL' | 'CONTINUOUS' | 'NOT_APPLICABLE'
  unit?: string | null
  entries: SpatialLegendEntry[]
  presentationPaletteSeparate: boolean
  textIsAuthoritative: boolean
}

export interface SpatialRenderability {
  renderable: boolean
  checks: Record<string, boolean>
  reasonCodes: string[]
}

export interface RenderableSpatialArtifact {
  artifactId: string
  resultId: string
  artifactRole: string
  mediaType: string
  storageIdentity: string
  authorizationScope: {
    orgId?: string | null
    farmId?: string | null
    fieldId?: string | null
    seasonId?: string | null
    objectBound: true
  }
  renderability: SpatialRenderability & { renderable: true }
  renderTransport: Exclude<SpatialTransport, 'ARTIFACT_ONLY'>
  renderUrl: string
  sourceCrs: string
  displayCrs: string
  extent: SpatialExtent
  width: number
  height: number
  geotransform: [number, number, number, number, number, number]
  nodata?: number | null
  valueSemantics: string
  unit?: string | null
  legend?: SpatialLegend | null
  rangeCapable: boolean
  contentLength: number
  immutableIdentity: string
  createdAt: string
  provenance: Record<string, unknown>
  scientificSource: Record<string, unknown>
}

export interface SpatialArtifactDiagnostic {
  artifactId: string
  resultId: string
  artifactRole: string | null
  transport: SpatialTransport
  renderable: boolean
  reasonCodes: string[]
  contentLength: number | null
}

export interface SpatialFallbackPresentation {
  reason: SpatialFallbackReason
  title: string
  message: string
  artifactDownloadAvailable: boolean
}

export interface SpatialWorkspacePresentation {
  resultType: SpatialResultType
  artifact: RenderableSpatialArtifact | null
  fallback: SpatialFallbackPresentation | null
  diagnostics: SpatialArtifactDiagnostic[]
}
