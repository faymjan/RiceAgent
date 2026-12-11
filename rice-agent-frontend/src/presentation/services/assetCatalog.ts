import { getAgentWorkspaceContext } from '@/api/agentWorkspace'
import { listFarms, listFields, listImageryAssets, listSeasons } from '@/api/imagery'
import { mapCatalogAssetForUser } from '@/adapters/asset'
import type { AssetPresentation } from '@/domain/asset'
import type { WorkspaceAsset } from '@/types/agentWorkspace'

export interface AssetCatalogServices {
  listAssets: typeof listImageryAssets
  listFarms: typeof listFarms
  listFields: typeof listFields
  listSeasons: typeof listSeasons
  loadWorkspace: typeof getAgentWorkspaceContext
}

export interface AuthorizedAssetCatalog {
  items: AssetPresentation[]
  farms: Awaited<ReturnType<typeof listFarms>>
  fields: Awaited<ReturnType<typeof listFields>>
  seasons: Awaited<ReturnType<typeof listSeasons>>
  readinessFailureCount: number
}

const defaultServices: AssetCatalogServices = {
  listAssets: listImageryAssets,
  listFarms,
  listFields,
  listSeasons,
  loadWorkspace: getAgentWorkspaceContext,
}

export async function settleWithConcurrency<T, R>(
  items: readonly T[],
  limit: number,
  mapper: (item: T) => Promise<R>,
): Promise<PromiseSettledResult<R>[]> {
  const results: PromiseSettledResult<R>[] = new Array(items.length)
  let next = 0
  async function worker() {
    while (next < items.length) {
      const index = next++
      try {
        results[index] = { status: 'fulfilled', value: await mapper(items[index]) }
      } catch (reason) {
        results[index] = { status: 'rejected', reason }
      }
    }
  }
  await Promise.all(Array.from({ length: Math.min(Math.max(1, limit), items.length) }, worker))
  return results
}

export async function loadAuthorizedAssetCatalog(
  signal?: AbortSignal,
  services: AssetCatalogServices = defaultServices,
): Promise<AuthorizedAssetCatalog> {
  const [assetResponse, farms, fields, seasons] = await Promise.all([
    services.listAssets({ sort: 'capture_date_desc' }, signal),
    services.listFarms(signal),
    services.listFields({}, signal),
    services.listSeasons({}, signal),
  ])
  const scopeKeys = [...new Set(assetResponse.assets.map(asset => `${asset.farm_id}\u0000${asset.field_id}\u0000${asset.season_id}`))]
  const readinessOutcomes = await settleWithConcurrency(scopeKeys, 4, async key => {
    const [farmId, fieldId, seasonId] = key.split('\u0000')
    const workspace = await services.loadWorkspace({ farm_id: farmId, field_id: fieldId, season_id: seasonId }, signal)
    if (!workspace.fields.some(field => field.field_id === fieldId) || !workspace.seasons.some(season => season.season_id === seasonId)) {
      throw new Error('workspace scope was not confirmed')
    }
    return { key, assets: workspace.assets }
  })
  const readinessByScope = new Map<string, Map<string, WorkspaceAsset>>()
  let readinessFailureCount = 0
  readinessOutcomes.forEach(outcome => {
    if (outcome.status === 'rejected') {
      readinessFailureCount += 1
      return
    }
    readinessByScope.set(outcome.value.key, new Map(outcome.value.assets.map(asset => [asset.asset_id, asset])))
  })
  const farmById = new Map(farms.map(farm => [farm.farm_id, farm]))
  const fieldById = new Map(fields.map(field => [field.field_id, field]))
  const seasonById = new Map(seasons.map(season => [season.season_id, season]))
  const items = assetResponse.assets.map(asset => {
    const farm = farmById.get(asset.farm_id)
    const field = fieldById.get(asset.field_id)
    const season = seasonById.get(asset.season_id)
    const scopeVerified = Boolean(
      farm && field && season
      && field.farm_id === asset.farm_id
      && season.farm_id === asset.farm_id
      && season.field_id === asset.field_id,
    )
    const key = `${asset.farm_id}\u0000${asset.field_id}\u0000${asset.season_id}`
    return mapCatalogAssetForUser(asset, {
      farmName: farm?.farm_name,
      fieldName: field?.field_name,
      seasonName: season?.season_name || (season ? `${season.year} ${season.crop}` : undefined),
      verified: scopeVerified,
    }, readinessByScope.get(key)?.get(asset.asset_id))
  })
  return { items, farms, fields, seasons, readinessFailureCount }
}
