export const ROUTE_NAMES = {
  root: 'root',
  login: 'login',
  assistant: 'assistant',
  assistantConversation: 'assistant-conversation',
  farms: 'farms',
  fieldDetail: 'field-detail',
  assets: 'assets',
  results: 'results',
  resultDetail: 'result-detail',
  tasks: 'tasks',
  taskDetail: 'task-detail',
  knowledge: 'knowledge',
  expert: 'expert',
  expertCultivation: 'expert-cultivation',
  expertPhenology: 'expert-phenology',
  expertRgb: 'expert-rgb',
  expertMultispectral: 'expert-multispectral',
  expertSatellite: 'expert-satellite',
  admin: 'admin',
  notFound: 'not-found',
} as const

export type RouteName = typeof ROUTE_NAMES[keyof typeof ROUTE_NAMES]
