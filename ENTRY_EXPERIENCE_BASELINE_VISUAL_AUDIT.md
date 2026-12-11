# Rice Agent Entry Experience — Baseline Visual Audit

Date: 2026-09-10  
Viewports: 1440×900 and 390×844  
Runtime: real Vue app/components in Chromium with deterministic test-only HTTP states

## Page/state matrix

| Surface | 1440 | 390 | Finding | Action |
|---|---|---|---|---|
| Root/public entry | `MAJOR` | N/A | Root is an auth redirect, not a landing page. It inherited the undersized login-card presentation. | Keep route contract; no landing created. |
| Login | `MAJOR` | `MAJOR` | Small generic card, excessive unused canvas, weak loaded-product feel; 40px mobile inputs; no password visibility control. | Entry-scoped visual and accessibility polish. |
| Register | N/A | N/A | Real flow absent. | No page created. |
| Verify | N/A | N/A | Real flow absent. | No page created. |
| Forgot/reset | N/A | N/A | Real flow absent. | No page created. |
| Invalid credentials | `MAJOR` | N/A | Browser 401 triggered the global expiry event before mapped copy rendered. | Presentation-event guard only. |
| Service unavailable | `MINOR` | `MINOR` | Safe Chinese text existed, but error hierarchy lacked a title and inherited generic card feel. | Productized inline alert. |
| Session expired | `MAJOR` | `MAJOR` | Visually identical to ordinary login; no reason or next step. | Amber session-expired notice. |
| Auth loading | `MAJOR` | N/A | Generic card and static copy looked unfinished. | Productized status and reduced-motion-safe progress. |
| Unauthorized | `MAJOR` | `MAJOR` | Small status object floated in a mostly empty page; mobile action was 40px. | Entry-continuous access boundary and 48px action. |
| Assistant continuity reference | `PASS` | N/A | Frozen V5 Assistant establishes brand, type, and teal/deep-ocean authority. | Screenshot only; no source edit. |

## Criteria audit

| Criterion | Baseline | Candidate |
|---|---|---|
| Brand continuity | `MAJOR` | `PASS` |
| Layout completeness | `MAJOR` | `PASS` |
| Typography | `MINOR` | `PASS` |
| Form finish | `MAJOR` | `PASS` |
| Primary action | `PASS` | `PASS` |
| Secondary action | `PASS` | `PASS` — nonexistent flows were not invented |
| Error hierarchy | `MAJOR` | `PASS` |
| Loaded-product feel | `MAJOR` | `PASS` |
| Mobile composition | `MAJOR` | `PASS` |
| Accessibility | `MAJOR` | `PASS` |
| Security copy | `MINOR` | `PASS` |
| V5 visual continuity | `MAJOR` | `PASS` |

## Automated capture facts

- Baseline scenarios: 12
- Horizontal overflow: 0
- Missing accessible names: 0
- Mobile touch targets below 44px: 7 baseline candidates
- Raw 401/403/Axios/Network Error UI copy: 0
- Browser page exceptions: 0
- Expected failed-resource diagnostics for deliberate 401/503 states are retained separately from unexpected console errors.

Baseline boards:

- `ENTRY_EXPERIENCE_BASELINE_1440_MATRIX.png`
- `ENTRY_EXPERIENCE_BASELINE_390_MATRIX.png`
- `ENTRY_EXPERIENCE_BEFORE_AFTER_1440.png`

