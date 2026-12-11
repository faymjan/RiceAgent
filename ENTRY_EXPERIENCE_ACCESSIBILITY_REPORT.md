# Entry Experience Accessibility Report

## Verified

- Native label association for identifier and password.
- Password visibility control exposes “显示密码” / “隐藏密码” and `aria-pressed`.
- DOM form order is identifier → password → visibility control → error/status → submit.
- Native form submit preserves Enter behavior.
- Error alerts use the existing `role="alert"` / assertive live-region primitive.
- Session restoring uses `role="status"`, `aria-live="polite"`, and `aria-busy="true"`.
- Focus-visible remains governed by the V5 global focus tokens.
- Disabled inputs, visibility control, and submit retain native disabled semantics.
- Captured mobile targets are at least 44px; critical entry controls are 48px.
- No horizontal overflow or missing accessible control name was detected.
- Reduced-motion mode stops repeated entry animations.
- Default screenshot focus is cleared; no unrelated focus contamination is present.
- No raw HTTP status, English transport error, raw enum, or stack trace is visible.

## Browser evidence

Chromium automation captured 12 real app/component states with viewport set before navigation, reduced motion enabled, fonts ready, and two-frame layout stabilization. The workstation browser-provider bridge was unavailable after the prescribed reset/retries, so deterministic local Chromium evidence is the runtime authority for this handoff.

`ACCESSIBILITY_GATE = PASS`

