/** Test-only visual capture contract. Never imported by the production bundle. */
export const FIELD_OVERVIEW_READY_SELECTORS = Object.freeze({
  loading: '.field-page__loading',
  workspace: '.field-page__workspace',
  header: '.field-page__workspace .app-page-header',
  overview: '.field-overview',
  summary: '.field-overview__situation',
  dataReadiness: '.field-overview__data-list',
  records: '.field-overview__timeline',
  activeOverviewTab: '#field-detail-tab-overview[aria-selected="true"]',
})

export function isFieldOverviewReady(snapshot) {
  return snapshot.routeResolved
    && !snapshot.loading
    && snapshot.workspace
    && snapshot.header
    && snapshot.overview
    && snapshot.summary
    && snapshot.dataReadiness
    && snapshot.records
    && snapshot.activeOverviewTab
}
