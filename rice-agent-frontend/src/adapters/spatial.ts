import type {
  RenderableSpatialArtifact,
  SpatialExtent,
  SpatialLegend,
  SpatialLegendEntry,
  SpatialTransport,
  SpatialArtifactDiagnostic,
  SpatialFallbackPresentation,
  SpatialResultType,
  SpatialWorkspacePresentation,
} from '@/domain/spatial'

type RawRecord = Record<string, unknown>

function record(value: unknown): RawRecord | null {
  return value !== null && typeof value === 'object' && !Array.isArray(value) ? value as RawRecord : null
}

function text(value: unknown): string | null {
  return typeof value === 'string' && value.length > 0 ? value : null
}

function finite(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

function mapExtent(value: unknown): SpatialExtent | null {
  const raw = record(value)
  if (!raw) return null
  const minX = finite(raw.min_x)
  const minY = finite(raw.min_y)
  const maxX = finite(raw.max_x)
  const maxY = finite(raw.max_y)
  if (minX === null || minY === null || maxX === null || maxY === null || minX >= maxX || minY >= maxY) return null
  return { minX, minY, maxX, maxY }
}

function mapLegendEntry(value: unknown): SpatialLegendEntry | null {
  const raw = record(value)
  const label = text(raw?.label)
  const semanticRole = text(raw?.semantic_role)
  if (!raw || !label || !semanticRole) return null
  return {
    label,
    value: typeof raw.value === 'number' || typeof raw.value === 'string' ? raw.value : null,
    minValue: finite(raw.min_value),
    maxValue: finite(raw.max_value),
    unit: text(raw.unit),
    displayColor: text(raw.display_color),
    semanticRole,
  }
}

function mapLegend(value: unknown): SpatialLegend | null {
  const raw = record(value)
  const source = text(raw?.source)
  const kind = text(raw?.kind)
  if (!raw || !source || !['CATEGORICAL', 'CONTINUOUS', 'NOT_APPLICABLE'].includes(kind || '')) return null
  const entries = Array.isArray(raw.entries) ? raw.entries.map(mapLegendEntry).filter((item): item is SpatialLegendEntry => Boolean(item)) : []
  return {
    source,
    kind: kind as SpatialLegend['kind'],
    unit: text(raw.unit),
    entries,
    presentationPaletteSeparate: raw.presentation_palette_separate === true,
    textIsAuthoritative: raw.text_is_authoritative === true,
  }
}

function mapDiagnostic(value: unknown): SpatialArtifactDiagnostic | null {
  const raw = record(value)
  const renderability = record(raw?.renderability)
  const artifactId = text(raw?.artifact_id)
  const resultId = text(raw?.result_id)
  const transport = text(raw?.render_transport)
  if (!raw || !renderability || !artifactId || !resultId || !transport || !['COG_RANGE', 'PREVIEW', 'TILE', 'GEOJSON', 'ARTIFACT_ONLY'].includes(transport)) return null
  return {
    artifactId,
    resultId,
    artifactRole: text(raw.artifact_role),
    transport: transport as SpatialTransport,
    renderable: renderability.renderable === true,
    reasonCodes: Array.isArray(renderability.reason_codes) ? renderability.reason_codes.filter((item): item is string => typeof item === 'string') : [],
    contentLength: finite(raw.content_length),
  }
}

function validPresentationColor(value: string | null | undefined) {
  return Boolean(value && /^#[0-9a-f]{6}$/i.test(value))
}

export function mapRenderableSpatialArtifact(value: unknown): RenderableSpatialArtifact | null {
  const raw = record(value)
  const renderability = record(raw?.renderability)
  const scope = record(raw?.authorization_scope)
  const checks = record(renderability?.checks)
  const transport = text(raw?.render_transport) as SpatialTransport | null
  const extent = mapExtent(raw?.extent)
  const transform = Array.isArray(raw?.geotransform) ? raw.geotransform.map(finite) : []
  const requiredText = {
    artifactId: text(raw?.artifact_id),
    resultId: text(raw?.result_id),
    artifactRole: text(raw?.artifact_role),
    mediaType: text(raw?.media_type),
    storageIdentity: text(raw?.storage_identity),
    renderUrl: text(raw?.render_url),
    sourceCrs: text(raw?.source_crs),
    displayCrs: text(raw?.display_crs),
    valueSemantics: text(raw?.value_semantics),
    immutableIdentity: text(raw?.immutable_identity),
    createdAt: text(raw?.created_at),
  }
  if (
    !raw || !renderability || renderability.renderable !== true || !scope || scope.object_bound !== true || !checks ||
    !transport || transport !== 'COG_RANGE' || !extent || transform.length !== 6 || transform.some((part) => part === null) ||
    Object.values(requiredText).some((part) => part === null) || raw.range_capable !== true
  ) return null
  const width = finite(raw.width)
  const height = finite(raw.height)
  const contentLength = finite(raw.content_length)
  if (!width || !height || !contentLength) return null
  const reasons = Array.isArray(renderability.reason_codes)
    ? renderability.reason_codes.filter((item): item is string => typeof item === 'string')
    : []
  const legend = mapLegend(raw.legend)
  if (!legend || !legend.presentationPaletteSeparate || !legend.textIsAuthoritative || !legend.entries.length || legend.entries.some(entry => !validPresentationColor(entry.displayColor))) return null
  if (Object.values(checks).some(check => check !== true)) return null
  return {
    artifactId: requiredText.artifactId!,
    resultId: requiredText.resultId!,
    artifactRole: requiredText.artifactRole!,
    mediaType: requiredText.mediaType!,
    storageIdentity: requiredText.storageIdentity!,
    authorizationScope: {
      orgId: text(scope.org_id),
      farmId: text(scope.farm_id),
      fieldId: text(scope.field_id),
      seasonId: text(scope.season_id),
      objectBound: true,
    },
    renderability: { renderable: true, checks: checks as Record<string, boolean>, reasonCodes: reasons },
    renderTransport: transport as RenderableSpatialArtifact['renderTransport'],
    renderUrl: requiredText.renderUrl!,
    sourceCrs: requiredText.sourceCrs!,
    displayCrs: requiredText.displayCrs!,
    extent,
    width,
    height,
    geotransform: transform as RenderableSpatialArtifact['geotransform'],
    nodata: finite(raw.nodata),
    valueSemantics: requiredText.valueSemantics!,
    unit: text(raw.unit),
    legend,
    rangeCapable: true,
    contentLength,
    immutableIdentity: requiredText.immutableIdentity!,
    createdAt: requiredText.createdAt!,
    provenance: record(raw.provenance) || {},
    scientificSource: record(raw.scientific_source) || {},
  }
}


const FALLBACK_COPY: Record<SpatialFallbackPresentation['reason'], Omit<SpatialFallbackPresentation, 'reason' | 'artifactDownloadAvailable'>> = {
  RESULT_UNREADABLE: { title: '成果尚不可读取', message: '执行状态不能替代成果可读性核验，当前不会初始化地图。' },
  ARTIFACT_UNAUTHORIZED: { title: '空间文件不可访问', message: '当前账号没有获得该空间文件的授权，不会显示地图或下载入口。' },
  ARTIFACT_NOT_RENDERABLE: { title: '空间成果尚无可显示地图', message: '当前尚未接入已核验的地图预览。已登记文件请在“文件状态”查看并按权限下载。' },
  CRS_UNKNOWN: { title: '坐标参考尚未确认', message: '空间文件缺少经验证的坐标参考，当前仅保留受控文件交付。' },
  EXTENT_UNKNOWN: { title: '空间范围尚未确认', message: '空间文件缺少经验证的范围，当前不会猜测位置或缩放范围。' },
  LEGEND_MISSING: { title: '图例信息不完整', message: '缺少可信等级、剂量或单位信息，当前不会根据颜色推断科学值。' },
  ARTIFACT_TOO_LARGE: { title: '文件仅支持下载', message: '原始空间文件过大且不符合浏览器安全加载策略，当前不会直接载入。' },
  RANGE_LOAD_FAILED: { title: '地图加载未完成', message: '授权分段加载失败，文本结论与受控文件仍然可用。' },
  M3M_BAND_UNRESOLVED: { title: '多光谱成果暂不可预览', message: '多光谱波段对应关系尚未确认，当前没有可信可预览的多光谱空间成果。' },
  SATELLITE_FIXTURE_UNAVAILABLE: { title: '卫星空间成果暂不可预览', message: '当前没有满足范围、坐标参考、图例、授权与性能门禁的真实卫星空间成果。' },
}

function reasonFromDiagnostics(resultType: SpatialResultType, diagnostics: SpatialArtifactDiagnostic[]): SpatialFallbackPresentation['reason'] {
  if (resultType === 'multispectral') return 'M3M_BAND_UNRESOLVED'
  if (resultType === 'satellite') return 'SATELLITE_FIXTURE_UNAVAILABLE'
  const reasons = new Set(diagnostics.flatMap(item => item.reasonCodes))
  if (reasons.has('AUTHORIZED') || reasons.has('ARTIFACT_MEMBERSHIP')) return 'ARTIFACT_UNAUTHORIZED'
  if (reasons.has('CRS_VERIFIED')) return 'CRS_UNKNOWN'
  if (reasons.has('EXTENT_VERIFIED')) return 'EXTENT_UNKNOWN'
  if (reasons.has('LEGEND_VERIFIED_OR_NOT_REQUIRED')) return 'LEGEND_MISSING'
  if (reasons.has('PERFORMANCE_SAFE')) return 'ARTIFACT_TOO_LARGE'
  return 'ARTIFACT_NOT_RENDERABLE'
}

export function mapSpatialWorkspace(
  resultType: SpatialResultType,
  descriptors: unknown[],
  artifactDownloadAvailable: boolean,
): SpatialWorkspacePresentation {
  const diagnostics = descriptors.map(mapDiagnostic).filter((item): item is SpatialArtifactDiagnostic => Boolean(item))
  const renderable = descriptors.map(mapRenderableSpatialArtifact).filter((item): item is RenderableSpatialArtifact => Boolean(item))
  const artifact = renderable.find(item => item.artifactRole === 'display_derivative') || renderable[0] || null
  if (artifact && artifact.sourceCrs === 'EPSG:4326' && artifact.displayCrs === 'EPSG:4326') {
    return { resultType, artifact, fallback: null, diagnostics }
  }
  const spatialCandidates = descriptors.map(record).filter((item): item is RawRecord => Boolean(item && (item.render_transport !== 'ARTIFACT_ONLY' || record(item.renderability)?.renderable === true)))
  const candidateMissingCrs = spatialCandidates.some(item => !text(item.source_crs) || !text(item.display_crs))
  const candidateMissingExtent = spatialCandidates.some(item => !mapExtent(item.extent))
  const candidateMissingLegend = spatialCandidates.some(item => !mapLegend(item.legend))
  const reason = artifact || candidateMissingCrs
    ? 'CRS_UNKNOWN'
    : candidateMissingExtent
      ? 'EXTENT_UNKNOWN'
      : candidateMissingLegend
        ? 'LEGEND_MISSING'
        : reasonFromDiagnostics(resultType, diagnostics)
  return {
    resultType,
    artifact: null,
    fallback: { reason, ...FALLBACK_COPY[reason], artifactDownloadAvailable },
    diagnostics,
  }
}

export function mapSpatialTransportFailure(artifactDownloadAvailable: boolean): SpatialFallbackPresentation {
  return { reason: 'RANGE_LOAD_FAILED', ...FALLBACK_COPY.RANGE_LOAD_FAILED, artifactDownloadAvailable }
}

export function mapSpatialFallback(reason: SpatialFallbackPresentation['reason'], artifactDownloadAvailable: boolean): SpatialFallbackPresentation {
  return { reason, ...FALLBACK_COPY[reason], artifactDownloadAvailable }
}
