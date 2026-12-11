# FINAL VISUAL PRODUCT GATE

Audit date: 2026-09-16. Examined Agent code commit: `7e7a4e4225366991a27391dce51e6c646a7af980`. Canonical release source: `0afac406ba6a29dc916062df6a3f3af9765436c5`.

No deployment, production database access, production data execution, new external runtime run, scientific-formula change, or automatic cross-algorithm chain.

## Coverage and provenance

Widths: 1920, 1440, 1024, 768, 390 CSS pixels. Real Chromium + existing Vue routes and styles, using isolated TEST ONLY HTTP responses. No native algorithm submission or production data. Browser captures are a product/UI audit, not a new runtime claim.

218 accepted captures: 90 general-route captures, 20 supplemental login/loading/source-detail/session-expiry captures, 25 Phenology state captures, 83 workflow/interaction captures. The first general script used `/login`, which reached Not Found; those five captures are explicitly superseded/excluded. The actual route `/auth/login` was then checked at all widths with its `.login-page` selector; API-driven session expiry was separately verified using `.login-page__session-alert`. No invalid login coverage is counted.

| Area | Covered states / checks |
| --- | --- |
| Assistant | Home, selectable multi-candidate decision, selection-required Continue, existing result reuse, mobile composer and context |
| Farm/Field | Real route shells, field links, back preserves execution draft, browse context separate from scope |
| Task/Result | Running, failure, existing success, empty, unavailable/error, loading skeleton, readable output separate from execution |
| RGB | Ready, blocked, changed-input invalidation, unknown outcome reconciliation, cancel requested, mobile primary action above nav |
| M3M | Authority-blocked full workspace; no active split-band entry |
| Cultivation | Field selection, six read-only soil values, source drawer, binding, inputs, blocked preflight, partial-success fixture, persisted draft |
| Satellite | Real map/background, settings panel and mobile layout, unavailable/empty source handling via contracts and previous verified Satellite state evidence; no fake prescription overlay |
| Phenology | Direct ready, transplant dates ready but applicability blocked, missing weather, running, native-result snapshot success; ten-stage vertical mobile timeline |
| Knowledge/Evidence | List, source reading surface, degraded source state; route and return behavior contracts retained |
| Global | Unauthorized, Not Found, actual login/session-expired; page-level service-error and loading presentation |

## Review findings

All accepted captures have no horizontal overflow or page script errors. Interaction checks prove form focus and primary actions clear the mobile nav, source drawer clears it, browser back preserves drafts, input changes invalidate eligibility, and unknown-result replay preserves exact request identity. Reduced motion is honored in workflow captures. The actual CSS/font loading metrics and browser screenshots are in the manifests.

Human visual spot review by the auditing agent inspected 390px Satellite/RGB/Phenology/Unauthorized and 1440px Assistant/Result, plus supplemental source/loading/login and workflow screenshots. This is not claimed as a separate human stakeholder sign-off. Full-page screenshots show fixed bottom navigation at the initial viewport position; interaction viewport assertions verify that it does not block the tested controls.

No poster replacement, global visual redesign, fake map/statistic, or palette migration was performed. Existing compact provenance typography is retained as P2. The 13 baseline tests are resolved without treating a screenshot fixture as live backend authority. General-route Satellite capture verifies layout, not successful STAC availability. Responsive gate = PASS; visual product gate = PASS_WITH_DOCUMENTED_CONTROLLED_SCOPE.
