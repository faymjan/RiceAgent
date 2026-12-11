# Rice Agent Entry Experience — Full Gate Report

Date: 2026-09-10  
Branch: `visual/entry-experience-final-v1`  
Source base: `ffd6c041dc707f88ef576b6b8176e8be4cb4663a`

## Final result

`ENGINEERING_GATE = PASS`  
`AUTOMATED_VISUAL_GATE = COMPLETE_CANDIDATE`

| Gate | Result | Evidence |
|---|---:|---|
| Typecheck | PASS | `npm run typecheck` |
| Entry/auth/router targeted | PASS | 33 tests: entry contract, router, auth store/isolation, Assistant freeze |
| Full frontend tests | PASS | 657/657 |
| Build | PASS | `vue-tsc && vite build`; 2480 modules transformed |
| Production bundle fixture leak scan | PASS | 0 test fixture/review credential markers in `dist` |
| Entry production-dist smoke | PASS | 6/6: root redirect, protected intended return, invalid login, service error, expired session, unauthorized |
| V5 global runtime regression | PASS | 21/21 production-dist scenarios |
| Backend auth contract regression | PASS | 2/2 controlled-session tests; backend source unchanged |
| Visual capture | COMPLETE_CANDIDATE | 12/12 states at required viewports |
| Responsive | PASS | overflow 0; sub-44px targets 0 |
| Accessibility | PASS | missing names 0; page errors 0; reduced-motion and live regions verified |
| Raw auth error scan | PASS | visible raw error count 0 |
| Assistant freeze | PASS | homepage/conversation source diff 0 |
| Professional Tools freeze | PASS | Professional Tool source diff 0 |

## Browser diagnostics

- `REAL_BROWSER_CONSOLE_ERRORS = 0` unexpected/actionable errors.
- Deliberate 401/503 negative-state requests cause Chromium failed-resource diagnostics: 9 in the visual matrix and 6 in the production-dist smoke. These are recorded separately and are not application console exceptions.
- `REAL_BROWSER_PAGE_ERRORS = 0`.
- `HORIZONTAL_OVERFLOW_COUNT = 0`.
- `MISSING_LABEL_COUNT = 0`.
- `SMALL_TOUCH_TARGET_COUNT = 0`.
- `RAW_AUTH_ERROR_COUNT = 0`.

## Redirect/runtime facts

- `/` → `/assistant` → `/auth/login?redirect=/assistant` when unauthenticated.
- Cold protected deep link `/results` → `/auth/login?redirect=/results`.
- Successful fixture login → original `/results`.
- Active session-expiry event → `/auth/login` with productized warning; existing contract then returns to the default workspace.
- `/admin` without capability stays `/admin` and renders the productized access boundary.

## Scope integrity

`AUTH_CONTRACT_MODIFIED = false`  
`ASSISTANT_HOMEPAGE_SOURCE_MODIFIED = false`  
`ASSISTANT_CONVERSATION_SOURCE_MODIFIED = false`

No push, PR, merge, deployment, backend auth change, Assistant redesign, or Professional Tool redesign was performed.

