import type { ArtifactForUser, ArtifactPresentationGroup } from '@/domain/artifact'

export interface RawArtifactForMapping {
  file_id?: unknown
  file_name?: unknown
  file_type?: unknown
  status?: unknown
  availability?: unknown
  proxy_download_url?: unknown
  artifact_role?: unknown
  size_bytes?: unknown
  file_size?: unknown
}

function presentationGroup(type: string, role: string): ArtifactPresentationGroup {
  const normalizedRole = role.toLowerCase()
  const normalizedType = type.toLowerCase().replace(/^\./, '')
  if (['preview', 'map_preview', 'quicklook', 'thumbnail', 'visualization'].includes(normalizedRole)) return 'preview'
  if (['machine', 'machine_execution', 'machine_package', 'prescription', 'prescription_package', 'recommended', 'deliverable'].includes(normalizedRole)) return 'recommended'
  if (['gis', 'spatial', 'raster', 'vector', 'analysis_prescription', 'analysis_nitrogen_requirement'].includes(normalizedRole)) return 'gis'
  if (['technical', 'metadata', 'diagnostic', 'log'].includes(normalizedRole)) return 'technical'
  if (['preview', 'quicklook', 'thumbnail', 'png', 'jpg', 'jpeg', 'webp', 'svg'].includes(normalizedType)) return 'preview'
  if (['tif', 'tiff', 'geotiff', 'shp', 'gpkg', 'geojson', 'tfw', 'prj'].includes(normalizedType)) return 'gis'
  if (['dji', 'rx', 'isobus'].includes(normalizedType)) return 'recommended'
  if (['result_zip', 'report_pdf'].includes(normalizedType)) return 'recommended'
  return 'technical'
}

export function mapArtifactForUser(raw: RawArtifactForMapping): ArtifactForUser {
  const id = typeof raw.file_id === 'string' ? raw.file_id : ''
  const name = typeof raw.file_name === 'string' ? raw.file_name : '结果文件'
  const type = typeof raw.file_type === 'string' ? raw.file_type : ''
  const role = typeof raw.artifact_role === 'string' ? raw.artifact_role : ''
  const unavailable = String(raw.availability || raw.status || '').toLowerCase() === 'unavailable'
  const downloadable = !unavailable && typeof raw.proxy_download_url === 'string' && raw.proxy_download_url.length > 0
  return {
    id,
    name,
    group: presentationGroup(type, role),
    status: unavailable ? 'unavailable' : downloadable ? 'ready' : 'needs_attention',
    downloadable,
    downloadUrl: downloadable ? raw.proxy_download_url as string : null,
    fileType: type,
    sizeBytes: typeof raw.size_bytes === 'number' ? raw.size_bytes : typeof raw.file_size === 'number' ? raw.file_size : null,
    technicalDetail: { rawStatus: typeof raw.status === 'string' ? raw.status : undefined, rawCode: role || type || undefined },
  }
}
