# Rice Agent V5 Professional Tool Design Grammar

Status: `COMPLETE_CANDIDATE`
Authority baseline: Human-accepted RGB professional workbench, checkpoint `38e987cb8826990f2e732e5aab225e8cdc63c7dd`.

## 1. Purpose / scope

This document freezes the reusable presentation grammar proven by the RGB spatial-prescription tool. It governs professional-tool composition, hierarchy, controls, state communication, sidecar behavior, accessibility, and responsive adaptation. It does not authorize redesigning another tool or changing domain behavior.

## 2. Shared principles

- Keep one global application sidebar and one primary workspace.
- Make the task, its real inputs, and its next valid action visually dominant.
- Prefer continuous workflow rhythm and clear keylines over collections of unrelated cards.
- Use semantic tokens and honest product state; presentation must never invent evidence.
- Preserve each tool's domain grammar while sharing finish, hierarchy, and interaction quality.

## 3. Page anatomy

The accepted order is: optional lightweight hierarchy, application header, optional error alert, stage awareness, continuous workbench sections, then a single execution bar. The page owns its domain-specific sequence. Shared components own only stable presentation capabilities.

## 4. Application Header

Use `ProfessionalApplicationHeader` for a compact product identity: small tool-family eyebrow, one page title, one purpose sentence, actual health, and current readiness. It is an application header, not a campaign surface. It must not grow into a large marketing hero or duplicate execution details.

## 5. Breadcrumb / hierarchy

Breadcrumbs are optional and lightweight. They provide a real return path and concise hierarchy, use no card container, and remain wrappable at narrow widths. Never use them as a second navigation system or local sidebar.

## 6. Stage Awareness

Use `ProfessionalStageAwareness` for a short ordered process. Exactly one stage may be current; a current stage is never also complete. Completed stages may show a check. Buttons use `aria-current="step"`, announce state, and navigate with reduced-motion-aware scrolling. Do not present fabricated progress percentages.

## 7. Workbench sections

`ProfessionalWorkbench` supplies one bounded, continuous surface. `ProfessionalWorkbenchSection` supplies the index, heading, description, section rhythm, and optional subtle surface. Sections may contain different domain controls; they are not independent dashboard cards. A page may omit, reorder, or replace sections when its task model requires it.

## 8. Form/control finish

Controls use the existing design-system fields plus professional control-border and focus roles. Labels stay visible, concise, and close to their controls. Focus must remain obvious, validation must attach to the owning group, and controls must not retain default-browser form feel. One-off dimensions stay component-owned rather than becoming global tokens.

## 9. Asset state presentation

`InputAssetSelector` exposes `compactStatus` for a selected or registered asset summary. Show the real asset name, sensor label, eligibility message, and registration/attention state. Green is a compact status signal, not a large decorative fill. Missing or uncertain metadata remains explicit and fail-closed.

## 10. AUTO / USER_RANGE

`StandardParameters` exposes `doseControl` for the professional two-mode presentation. AUTO and USER_RANGE remain domain values. The mode control is a real radio group with mutually exclusive `aria-checked` state. USER_RANGE keeps stable field names, labels, units (`kg/亩`), group-level description, and real min/max validation. Do not translate presentation labels into altered payload semantics.

## 11. Readiness / warning / blocked states

Readiness means all known prerequisites permit the next real operation; it is not model confidence. Attention identifies a resolvable input or validation issue. Blocked identifies a truth or authorization boundary. State color supplements text and iconography and must use V2 or professional semantic roles, never tool-specific random colors.

## 12. Execution Bar

`SubmitArea` exposes `executionBar` for one compact final action area. It combines real execution status, a short input summary, the eligibility check, the valid primary action, and real task/result handoffs. It replaces duplicate readiness/action panels. Actions wrap safely on tablet and stack on narrow mobile.

## 13. Contextual Sidecar policy

Route metadata is the shell authority. `persistent` permits the existing desktop context panel; `drawer` is on-demand; `task-state-only` forbids a Ready-state permanent rail. For `task-state-only`, a Running task sidecar may appear only when a real task state and identifier exist, and a Result handoff may appear only for a real readable result. RGB Running and Result visual fixtures remain `BLOCKED_REAL_STATE_REQUIRED`.

## 14. Color roles

Professional roles live in `src/design/tokens.css` under `--v2-professional-*`: canvas/surface, deep-ocean identity hierarchy, interactive accent, divider/keyline, secondary/meta text, control border/focus, ready, attention, and execution surface. Existing V2 canvas, surface, success, warning, danger, typography, radius, and focus roles remain authoritative where meanings match. Do not change global token meanings or recolor Assistant to satisfy a professional tool.

## 15. Typography roles

Use the global sans and mono families. The application title is compact and operational; section headings are subordinate; indices and technical identifiers may use the mono family. Labels and state copy remain readable at accepted sizes. Avoid display-scale campaign typography.

## 16. Spacing / boundaries

Use the V2 four-pixel grid where it expresses the role. A small number of accepted component-owned values may preserve precise geometry. Center the workbench with controlled width, use keylines to separate sections, and avoid heavy shadows or nested borders. Whitespace should clarify sequence, not create fake modules.

## 17. Responsive rules

- 1920/1440: center the bounded workbench; keep compact stages and a horizontal execution bar when content fits; show no permanent second rail for `task-state-only`.
- 1024: retain the existing compact persistent global shell contract; keep the workbench readable; add no local sidebar.
- 768: use the existing tablet/mobile shell and bottom navigation; stage buttons stay usable; actions reflow without clipping.
- 390: recompose vertically rather than shrinking desktop; stack fields and execution actions; retain units; preserve touch targets and bottom-navigation safe inset; do not inject default focus.

No separate breakpoint system is introduced: the grammar aligns with the existing shell boundaries.

## 18. Accessibility rules

Retain semantic form controls, fieldsets, legends, labels, names, required state, and validation ownership. Stage and dose controls expose current/checked state programmatically. Interactive targets are touch-safe at mobile sizes. Keyboard focus is visible, initial page load does not contaminate focus, motion respects `prefers-reduced-motion`, and color is never the sole state carrier.

## 19. Truth-safe rules

Only backend or authorized store state may produce availability, eligibility, task, result, evidence, progress, or action claims. Never create a fake task ID, progress indicator, cancel action, readable result, evidence item, or success state for presentation. Missing M3M band truth remains fail-closed. Completion of a task does not imply that its result is readable.

## 20. Shared grammar ≠ identical pages

Shared grammar means common visual roles, small composable capabilities, shell policy, responsive behavior, and accessibility contracts. It does not mean identical page anatomy. Do not build a monolithic `UniversalProfessionalToolPage` with a wide prop matrix, and do not copy the RGB component tree literally into every tool.

## 21. Per-tool adaptation guidance

- Cultivation: organize around planning context and agronomic inputs; adopt shared header, section, form, and execution finish only where the planning sequence benefits.
- Phenology: foreground prediction inputs and timing/result semantics; do not manufacture a spatial-prescription stage model.
- RGB: retain the accepted three-stage spatial-prescription composition and `task-state-only` Ready policy.
- M3M: adapt asset presentation to verified multispectral/band requirements and preserve fail-closed uncertainty; visual productionization requires separate Human authorization.
- Satellite: adapt for its registered imagery, AOI, cadence, and result contract; do not assume RGB asset or dose-control anatomy.

Each tool must be handled one at a time after explicit selection and review.

## 22. Anti-patterns / forbidden regressions

The following are prohibited:

- a second sidebar or local navigation rail;
- a large marketing hero;
- a permanent right rail in Ready state for `task-state-only` routes;
- Card Soup or a giant white card used as the whole page;
- random module colors or copied per-tool hex values;
- default browser form feel;
- fake dashboard filler;
- fake state, evidence, task, progress, result, or handoff;
- copying RGB literally into every professional tool;
- one monolithic universal-page API;
- route-name exception chains in `AppShell`;
- breaking mobile bottom-nav clearance, introducing horizontal overflow, or forcing focus on load.
