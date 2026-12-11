import type { AgentAlgorithmCapability } from '@/types/agentAlgorithmTools'
import type { ExpertAssetModality, ExpertToolArchetype, ExpertToolKey } from '@/domain/expert'
import type { RouteName } from '@/router/routeNames'
import { ROUTE_NAMES } from '@/router/routeNames'

export interface ExpertToolConfig {
  key: ExpertToolKey
  archetype: ExpertToolArchetype
  title: string
  indexTitle: string
  purpose: string
  algorithmKey: string
  capability: AgentAlgorithmCapability
  serviceKey: string
  routeName: RouteName
  requiresFarm: true
  requiresField: boolean
  requiresSeason: true
  requiresAoi: boolean
  assetModality?: ExpertAssetModality
  supportsDoseControl: boolean
  surface: 'farm' | 'expert' | 'data'
  externalModel?: boolean
  workflowLabel: string
  primaryActionLabel: string
}

export const EXPERT_TOOL_CONFIGS: Record<ExpertToolKey, ExpertToolConfig> = {
  cultivation: { key: 'cultivation', archetype: 'planning', title: '栽培方案', indexTitle: '栽培方案', purpose: '围绕已确认的生产范围形成阶段化栽培方案。', workflowLabel: '规划', primaryActionLabel: '生成栽培方案', algorithmKey: 'cultivation', capability: 'cultivation_plan', serviceKey: 'cultivation', routeName: ROUTE_NAMES.expertCultivation, requiresFarm: true, requiresField: true, requiresSeason: true, requiresAoi: false, supportsDoseControl: false, surface: 'farm' },
  phenology: { key: 'phenology', archetype: 'prediction', title: '生育期预测', indexTitle: '生育期', purpose: '根据已确认的生产季信息预测生育进程。', workflowLabel: '预测', primaryActionLabel: '预测生育期', algorithmKey: 'phenology', capability: 'phenology_prediction', serviceKey: 'phenology', routeName: ROUTE_NAMES.expertPhenology, requiresFarm: true, requiresField: true, requiresSeason: true, requiresAoi: false, supportsDoseControl: false, surface: 'expert', externalModel: true },
  rgb: { key: 'rgb', archetype: 'spatial_prescription', title: '无人机 RGB 追肥处方', indexTitle: '无人机 RGB 追肥处方', purpose: '使用已确认的 RGB 影像生成空间追肥处方。', workflowLabel: '空间追肥', primaryActionLabel: '生成追肥处方', algorithmKey: 'rgb_fertilization', capability: 'fertilizer_prescription_analysis', serviceKey: 'rgb_fertilization', routeName: ROUTE_NAMES.expertRgb, requiresFarm: true, requiresField: true, requiresSeason: true, requiresAoi: false, assetModality: 'rgb', supportsDoseControl: true, surface: 'data' },
  multispectral: { key: 'multispectral', archetype: 'spatial_prescription', title: '无人机多光谱追肥处方', indexTitle: '无人机多光谱追肥处方', purpose: '使用波段来源已确认的多光谱影像生成空间追肥处方。', workflowLabel: '空间追肥', primaryActionLabel: '生成追肥处方', algorithmKey: 'multispectral_fertilization', capability: 'fertilizer_prescription_analysis', serviceKey: 'multispectral_fertilization', routeName: ROUTE_NAMES.expertMultispectral, requiresFarm: true, requiresField: true, requiresSeason: true, requiresAoi: false, assetModality: 'multispectral', supportsDoseControl: true, surface: 'data' },
  satellite: { key: 'satellite', archetype: 'spatial_prescription', title: '卫星追肥处方', indexTitle: '卫星追肥处方', purpose: '基于授权生产范围和已确认 AOI 生成卫星空间追肥处方。', workflowLabel: '空间追肥', primaryActionLabel: '生成追肥处方', algorithmKey: 'satellite_fertilization', capability: 'fertilizer_prescription_analysis', serviceKey: 'satellite_fertilization', routeName: ROUTE_NAMES.expertSatellite, requiresFarm: true, requiresField: false, requiresSeason: true, requiresAoi: true, supportsDoseControl: true, surface: 'data' },
}

export const EXPERT_TOOL_KEYS = Object.keys(EXPERT_TOOL_CONFIGS) as ExpertToolKey[]
export function getExpertToolConfig(key: ExpertToolKey) { return EXPERT_TOOL_CONFIGS[key] }
