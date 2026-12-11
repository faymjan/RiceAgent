# Entry Experience Affected Source Index

## Production presentation source

- `rice-agent-frontend/src/App.vue` — passes logged-out reason, prevents initial/login 401 events from being mislabeled as active-session expiry, and resolves the initial route before auth restore so the existing intended-route return works on cold deep links.
- `rice-agent-frontend/src/design/tokens.css` — adds entry-only semantic presentation colors.
- `rice-agent-frontend/src/presentation/components/entry/EntryExperienceShell.vue` — shared entry/authorization visual frame.
- `rice-agent-frontend/src/presentation/components/entry/PasswordField.vue` — accessible password visibility and touch-safe control.
- `rice-agent-frontend/src/presentation/pages/auth/LoginPage.vue` — final login, service error, invalid credentials, and expired-session presentation.
- `rice-agent-frontend/src/presentation/pages/system/SessionRestoringPage.vue` — productized auth loading state.
- `rice-agent-frontend/src/presentation/pages/system/AccessDeniedPage.vue` — productized capability-denied state.

## Test and evidence source

- `rice-agent-frontend/package.json`
- `rice-agent-frontend/tests/entry-experience-final.test.mjs`
- `rice-agent-frontend/tests/entry-experience-visual-capture.mjs`
- `rice-agent-frontend/scripts/build_entry_experience_boards.mjs`
- `rice-agent-frontend/tests/final-ui-runtime-smoke.mjs`
- `rice-agent-frontend/tests/fixtures/final-ui-visual-fixture-harness.ts`
- `rice-agent-frontend/tests/p9-global-ux.test.mjs`

## Explicitly untouched

- Backend source and auth tests
- Router route table and redirect sanitizer
- Auth store and API schemas
- Assistant homepage/conversation source
- Professional Tool source
