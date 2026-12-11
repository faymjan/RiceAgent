import type { RouteRecordRaw } from 'vue-router'
import LoginPage from '@/presentation/pages/auth/LoginPage.vue'
import { ROUTE_NAMES } from './routeNames'

const assistantMeta = { requiresAuth: true, productArea: 'workbench' as const, contextPanel: 'persistent' as const, requiredCapability: 'can_use_general_chat' as const }
const assistantComponents = {
  default: () => import('@/presentation/pages/assistant/AssistantPage.vue'),
  context: () => import('@/presentation/components/assistant/AssistantContextPanel.vue'),
}
const productionContext = () => import('@/presentation/components/production/ProductionContextPanel.vue')
const assetContext = () => import('@/presentation/components/assets/AssetContextPanel.vue')
const analysisContext = () => import('@/presentation/components/analysis/AnalysisContextPanel.vue')
const knowledgeContext = () => import('@/presentation/components/knowledge/KnowledgeContextPanel.vue')
const farmsMeta = { requiresAuth: true, productArea: 'production' as const, contextPanel: 'persistent' as const, requiredCapability: 'can_view_user_console' as const }
const resultsMeta = { requiresAuth: true, productArea: 'analysis' as const, contextPanel: 'persistent' as const, requiredCapability: 'can_view_algorithm_results' as const }
const tasksMeta = { requiresAuth: true, productArea: 'analysis' as const, contextPanel: 'persistent' as const, requiredCapability: 'can_view_algorithm_tasks' as const }
const expertMeta = { requiresAuth: true, productArea: 'professional' as const, contextPanel: 'persistent' as const, requiredCapability: 'can_create_algorithm_tasks' as const }

export const routes: RouteRecordRaw[] = [
  { path: '/', name: ROUTE_NAMES.root, redirect: { name: ROUTE_NAMES.assistant } },
  { path: '/auth/login', name: ROUTE_NAMES.login, component: LoginPage, meta: { productArea: 'auth' } },
  { path: '/assistant', name: ROUTE_NAMES.assistant, components: assistantComponents, meta: assistantMeta },
  { path: '/assistant/c/:conversationId', name: ROUTE_NAMES.assistantConversation, components: assistantComponents, meta: assistantMeta },
  { path: '/farms', name: ROUTE_NAMES.farms, components: { default: () => import('@/presentation/pages/farms/FarmsPage.vue'), context: productionContext }, meta: farmsMeta },
  { path: '/farms/:farmId', name: 'farmDetail', components: { default: () => import('@/presentation/pages/farms/FarmsPage.vue'), context: productionContext }, meta: farmsMeta },
  { path: '/fields/:fieldId', name: ROUTE_NAMES.fieldDetail, components: { default: () => import('@/presentation/pages/fields/FieldDetailPage.vue'), context: productionContext }, meta: { ...farmsMeta, requiredCapability: 'can_view_fields' } },
  { path: '/assets', name: ROUTE_NAMES.assets, components: { default: () => import('@/presentation/pages/assets/AssetsPage.vue'), context: assetContext }, meta: { requiresAuth: true, productArea: 'data', contextPanel: 'persistent', requiredCapability: 'can_view_imagery' } },
  { path: '/results', name: ROUTE_NAMES.results, components: { default: () => import('@/presentation/pages/results/ResultsPage.vue'), context: analysisContext }, meta: resultsMeta },
  { path: '/results/:resultId', name: ROUTE_NAMES.resultDetail, components: { default: () => import('@/presentation/pages/results/ResultDetailPage.vue'), context: analysisContext }, meta: resultsMeta },
  { path: '/tasks', name: ROUTE_NAMES.tasks, components: { default: () => import('@/presentation/pages/tasks/TasksPage.vue'), context: analysisContext }, meta: tasksMeta },
  { path: '/tasks/:taskId', name: ROUTE_NAMES.taskDetail, components: { default: () => import('@/presentation/pages/tasks/TaskDetailPage.vue'), context: analysisContext }, meta: tasksMeta },
  { path: '/knowledge', name: ROUTE_NAMES.knowledge, components: { default: () => import('@/presentation/pages/knowledge/KnowledgePage.vue'), context: knowledgeContext }, meta: { requiresAuth: true, productArea: 'knowledge', contextPanel: 'persistent' } },
  { path: '/expert', name: ROUTE_NAMES.expert, components: { default: () => import('@/presentation/pages/expert/ExpertIndexPage.vue'), context: productionContext }, meta: expertMeta },
  { path: '/expert/cultivation', name: ROUTE_NAMES.expertCultivation, components: { default: () => import('@/presentation/pages/expert/ProfessionalToolPage.vue'), context: productionContext }, props: { default: { toolKey: 'cultivation' } }, meta: { ...expertMeta, contextPanel: 'task-state-only' } },
  { path: '/expert/phenology', name: ROUTE_NAMES.expertPhenology, components: { default: () => import('@/presentation/pages/expert/ProfessionalToolPage.vue'), context: productionContext }, props: { default: { toolKey: 'phenology' } }, meta: { ...expertMeta, contextPanel: 'task-state-only' } },
  { path: '/expert/rgb', name: ROUTE_NAMES.expertRgb, components: { default: () => import('@/presentation/pages/expert/ProfessionalToolPage.vue'), context: productionContext }, props: { default: { toolKey: 'rgb' } }, meta: { ...expertMeta, contextPanel: 'task-state-only' } },
  { path: '/expert/multispectral', name: ROUTE_NAMES.expertMultispectral, components: { default: () => import('@/presentation/pages/expert/ProfessionalToolPage.vue'), context: productionContext }, props: { default: { toolKey: 'multispectral' } }, meta: { ...expertMeta, contextPanel: 'task-state-only' } },
  { path: '/expert/satellite', name: ROUTE_NAMES.expertSatellite, components: { default: () => import('@/presentation/pages/expert/ProfessionalToolPage.vue'), context: productionContext }, props: { default: { toolKey: 'satellite' } }, meta: { ...expertMeta, contextPanel: 'task-state-only' } },
  { path: '/admin', name: ROUTE_NAMES.admin, component: () => import('@/presentation/pages/admin/AdminGovernancePage.vue'), meta: { requiresAuth: true, productArea: 'system', requiredCapability: 'can_view_source_governance' } },
  { path: '/:pathMatch(.*)*', name: ROUTE_NAMES.notFound, component: () => import('@/presentation/pages/system/NotFoundPage.vue'), meta: { requiresAuth: true, productArea: 'system' } },
]
