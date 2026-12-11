# Rice Agent Entry Experience — Real Auth / Route Contract Audit

Date: 2026-09-10  
Source base: `ffd6c041dc707f88ef576b6b8176e8be4cb4663a`  
Audit mode: read-only contract inspection before presentation changes

## Contract inventory

| Contract | Result | Evidence |
|---|---:|---|
| `PUBLIC_LANDING_EXISTS` | `false` | `/` redirects to named route `assistant`; after initial router resolution, unauthenticated restore redirects to `/auth/login?redirect=/assistant`. |
| `LOGIN_EXISTS` | `true` | `/auth/login`; real `POST /api/auth/login` payload is `{ identifier, password }`. |
| `REGISTER_EXISTS` | `false` | No route, page, component, or API client contract. |
| `EMAIL_VERIFICATION_EXISTS` | `false` | No route, page, component, or API client contract. |
| `FORGOT_PASSWORD_EXISTS` | `false` | No route, page, component, or API client contract. |
| `RESET_PASSWORD_EXISTS` | `false` | No route, page, component, or API client contract. |
| `UNAUTHORIZED_EXISTS` | `true` | Capability-gated protected routes resolve through `RouteAccessBoundary` to `AccessDeniedPage`. |
| `SESSION_EXPIRED_EXISTS` | `true` | A protected API 401 dispatches `rice-agent:authentication-required`; the auth store clears scoped state with reason `expired` and returns to login. There is no separate route. |
| `AUTH_ERROR_PRESENTATION` (baseline) | `PARTIAL` | Service failure had mapped Chinese copy; invalid-login 401 was cleared by the global session-expiry event before it could render. |
| `AUTH_ERROR_PRESENTATION` (candidate) | `PRODUCTIZED` | Invalid credentials, service failure, initial restore, active-session expiry, and unauthorized are visually and semantically distinct. |

`PUBLIC_LANDING_ACTION = NO_NEW_LANDING_CREATED`

## Real authentication boundary

- Frontend uses `credentials: 'include'`; it does not create, store, or hardcode a bearer token.
- Backend creates a server-side session and returns an environment-named HttpOnly cookie. Cookie `secure`, `sameSite`, TTL, name, revocation, and path remain backend-owned and unchanged.
- Login response schema, auth context schema, capability model, permission checks, logout endpoint, and API paths are unchanged.
- Credential verification remains non-enumerating on the backend. Candidate UI maps 401 to “账号或密码错误。” without exposing backend detail.
- The frontend auth store still clears user-, organization-, context-, conversation-, and workspace-scoped state on logout or session expiry.

## Normal / QA isolation

- Production frontend source contains no QA token path, auth bypass, local auth flag, hardcoded user, or token storage.
- Authenticated visual fixtures remain under `tests/fixtures/**`, are not imported by `src/**`, and are scanned out of production bundles.
- Backend test/development identity fixtures are controlled by explicit environment flags. Production-mode tests confirm identity headers cannot forge a session.
- No QA/normal isolation source or configuration was modified in this task.

## Route and redirect behavior

| Scenario | Real behavior |
|---|---|
| Unauthenticated protected route | Auth restore fails closed, then routes to login. |
| Initial intended-route return | Supported through a sanitized internal `redirect` query; candidate waits for the initial router resolution before restore so a cold deep link supplies the declared route rather than `/`. External, protocol-relative, encoded-slash, and login self-targets are rejected. |
| Login success | Fetches `/api/auth/context` and then returns to sanitized redirect, otherwise Assistant. |
| Active session expires | Clears scoped state and returns to login. Existing contract does **not** preserve an intended route for reason `expired`; candidate copy truthfully says the default workspace follows login. |
| Logout | Clears frontend scoped state immediately, calls real logout, then the existing watcher presents login. |

The task did not change redirect-after-login, logout, cookie, token, permission, or session semantics. Two UI event guards prevent initial restore 401 and invalid-login 401 from being mislabeled as an expired active session; a router-readiness guard makes the already-declared intended-route return deterministic on cold deep links.

## Source authority

- Router: `rice-agent-frontend/src/router/routes.ts`, `access.ts`, `index.ts`
- App auth boundary: `rice-agent-frontend/src/App.vue`
- Store: `rice-agent-frontend/src/stores/auth.ts`
- API: `rice-agent-frontend/src/api/auth.ts`, `client.ts`
- Backend contract: `rice-agent-backend/app/routers/auth.py`, `services/session_auth_service.py`, `core/config.py`
- Contract tests: `rice-agent-frontend/tests/router-contract.test.mjs`, `p3-stores.test.mjs`; `rice-agent-backend/tests/test_trusted_session_auth.py`

`AUTH_CONTRACT_MODIFIED = false`
