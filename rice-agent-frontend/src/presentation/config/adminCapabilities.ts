import type { BackendAuthContext } from '@/api/auth'

export type ConsoleModuleKey =
  | 'user-overview' | 'field-management' | 'soil-data' | 'imagery' | 'algorithm-tasks'
  | 'expert-cultivation' | 'expert-phenology' | 'expert-rgb' | 'expert-multispectral' | 'expert-satellite'
  | 'farm-operations' | 'fertilizer-records' | 'yield-records' | 'field-dossier' | 'data-completeness'
  | 'member-collaboration' | 'user-profile' | 'platform-overview' | 'production-supervision'
  | 'admin-users' | 'admin-orgs' | 'platform-member-collaboration' | 'source-governance' | 'admin-kb'
  | 'data-governance' | 'algorithm-service-monitor' | 'algorithm-task-supervision'
  | 'trusted-result-supervision' | 'eval-center' | 'system-settings' | 'platform-profile'

export type ConsoleModuleFinalClassification =
  | 'MOVED_TO_USER_PRODUCT'
  | 'MOVED_TO_EXPERT'
  | 'OPERATIONAL_ADMIN'
  | 'READ_ONLY_ADMIN'
  | 'HIDE_FROM_PRODUCTION'
  | 'ROADMAP_ONLY'
  | 'REMOVE_PLACEHOLDER'

export interface ConsoleModuleFinalClassificationEntry {
  key: ConsoleModuleKey
  classification: ConsoleModuleFinalClassification
  productionVisible: boolean
  evidence: string
}

export const CONSOLE_MODULE_FINAL_CLASSIFICATIONS: ConsoleModuleFinalClassificationEntry[] = [
  { key: 'user-overview', classification: 'MOVED_TO_USER_PRODUCT', productionVisible: false, evidence: 'Assistant、Farms、Results 与 Tasks 已承接用户总览任务。' },
  { key: 'field-management', classification: 'MOVED_TO_USER_PRODUCT', productionVisible: false, evidence: '/farms 与 /fields/:fieldId 已提供授权田块闭环。' },
  { key: 'soil-data', classification: 'MOVED_TO_USER_PRODUCT', productionVisible: false, evidence: 'Field 数据分区已消费真实土壤 API。' },
  { key: 'imagery', classification: 'MOVED_TO_USER_PRODUCT', productionVisible: false, evidence: 'Field 数据分区与 Expert 工具已消费真实影像资产。' },
  { key: 'algorithm-tasks', classification: 'MOVED_TO_USER_PRODUCT', productionVisible: false, evidence: '/tasks 与 /results 已承接授权任务和成果。' },
  { key: 'expert-cultivation', classification: 'MOVED_TO_EXPERT', productionVisible: false, evidence: '/expert/cultivation 已提供真实工具闭环。' },
  { key: 'expert-phenology', classification: 'MOVED_TO_EXPERT', productionVisible: false, evidence: '/expert/phenology 已提供真实工具闭环。' },
  { key: 'expert-rgb', classification: 'MOVED_TO_EXPERT', productionVisible: false, evidence: '/expert/rgb 已提供真实工具闭环。' },
  { key: 'expert-multispectral', classification: 'MOVED_TO_EXPERT', productionVisible: false, evidence: '/expert/multispectral 已提供真实工具闭环。' },
  { key: 'expert-satellite', classification: 'MOVED_TO_EXPERT', productionVisible: false, evidence: '/expert/satellite 已提供真实工具闭环。' },
  { key: 'farm-operations', classification: 'MOVED_TO_USER_PRODUCT', productionVisible: false, evidence: 'Field 记录分区已提供授权农事记录闭环。' },
  { key: 'fertilizer-records', classification: 'MOVED_TO_USER_PRODUCT', productionVisible: false, evidence: 'Field 记录分区已提供授权施肥记录闭环。' },
  { key: 'yield-records', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前无收获记录模型与真实读写 API。' },
  { key: 'field-dossier', classification: 'MOVED_TO_USER_PRODUCT', productionVisible: false, evidence: 'Field Detail 已聚合授权概览、数据、记录与成果。' },
  { key: 'data-completeness', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前无完整度规则 API，不生成假评分。' },
  { key: 'member-collaboration', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前无成员授权读写 UI/API 闭环。' },
  { key: 'user-profile', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前只有认证上下文，无资料保存或安全设置闭环。' },
  { key: 'platform-overview', classification: 'REMOVE_PLACEHOLDER', productionVisible: false, evidence: '旧页面仅有待接入指标和模块文案。' },
  { key: 'production-supervision', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前无跨组织生产监管 API 或 capability。' },
  { key: 'admin-users', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前无用户 CRUD endpoint。' },
  { key: 'admin-orgs', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前无组织 CRUD endpoint。' },
  { key: 'platform-member-collaboration', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前无平台成员授权操作闭环。' },
  { key: 'source-governance', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '知识文档接口不等于 Source 治理后台，当前无产品闭环。' },
  { key: 'admin-kb', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前产品无知识治理管理 UI 与专门 capability。' },
  { key: 'data-governance', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前无治理规则、待办或处置 API。' },
  { key: 'algorithm-service-monitor', classification: 'HIDE_FROM_PRODUCTION', productionVisible: false, evidence: '健康 API 存在，但无专门 UI capability 与可达管理闭环。' },
  { key: 'algorithm-task-supervision', classification: 'HIDE_FROM_PRODUCTION', productionVisible: false, evidence: '现有任务 API 按用户数据范围授权，不是平台监管能力。' },
  { key: 'trusted-result-supervision', classification: 'HIDE_FROM_PRODUCTION', productionVisible: false, evidence: '现有成果 API 按任务范围授权，无平台处置闭环。' },
  { key: 'eval-center', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '后端只读评测摘要没有生产管理 UI 或专门 capability。' },
  { key: 'system-settings', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '认证提示 capability 存在，但没有系统设置 API。' },
  { key: 'platform-profile', classification: 'ROADMAP_ONLY', productionVisible: false, evidence: '当前无平台账号资料保存或安全设置闭环。' },
]

type UiCapability = keyof BackendAuthContext['ui_capabilities']

export interface OperationalAdminCapability {
  key: string
  capability: UiCapability
}

export const ADMIN_OPERATIONAL_CAPABILITIES: OperationalAdminCapability[] = []
// P6 exposes the existing organization-scoped document ledger as a read-only
// governance view. It does not infer any write, review, account, or system
// administration operation from the capability.
export const ADMIN_READ_ONLY_CAPABILITIES: OperationalAdminCapability[] = [
  { key: 'source-governance', capability: 'can_view_source_governance' },
]

export const ADMIN_OPERATIONAL_CAPABILITY_COUNT = ADMIN_OPERATIONAL_CAPABILITIES.length
export const ADMIN_READ_ONLY_CAPABILITY_COUNT = ADMIN_READ_ONLY_CAPABILITIES.length

export function hasAccessibleOperationalAdminCapability(
  capabilities: BackendAuthContext['ui_capabilities'] | null | undefined,
): boolean {
  return ADMIN_OPERATIONAL_CAPABILITIES.some((item) => Boolean(capabilities?.[item.capability]))
}

export function hasAccessibleAdminCapability(
  capabilities: BackendAuthContext['ui_capabilities'] | null | undefined,
): boolean {
  return [...ADMIN_OPERATIONAL_CAPABILITIES, ...ADMIN_READ_ONLY_CAPABILITIES]
    .some((item) => Boolean(capabilities?.[item.capability]))
}
