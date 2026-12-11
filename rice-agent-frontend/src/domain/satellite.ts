/** Satellite sync outcomes never imply native queue/cancel support. */
export function satelliteStatus(status: string) {
 return ({idle:'准备输入',SUBMITTING:'提交中',WAITING_REMOTE:'等待远端计算',success:'计算完成',reused:'已复用可读结果',failed:'计算失败',outcome_unconfirmed:'结果未确认',blocked:'尚不满足提交条件'} as Record<string,string>)[status] || '结果未确认'
}
export function locksSatellite(status:string){return ['SUBMITTING','WAITING_REMOTE','outcome_unconfirmed'].includes(status)}
export function isQualitative(summary:Record<string,unknown>){return summary.qualitative_degradation===true||summary.mode==='qualitative'||summary.semantic_type==='qualitative_zones'}
