# DEPLOYMENT READINESS

Audit date: 2026-09-16. Examined Agent code commit: `7e7a4e4225366991a27391dce51e6c646a7af980`. Canonical release source: `0afac406ba6a29dc916062df6a3f3af9765436c5`.

No deployment, production database access, production data execution, new external runtime run, scientific-formula change, or automatic cross-algorithm chain.

| Gate | Decision | Basis / remaining work |
| --- | --- | --- |
| LOCAL_DEMO_READY | YES, controlled scope | Source-pinned local services and authorized/fixture inputs; blocked modes remain visibly blocked. Not a statement that all local services are currently running. |
| CONTROLLED_QA_READY | YES | Current contracts, isolated SQLite tests, browser states and retained native evidence; no live production inputs. |
| PRODUCTION_DEPLOY_READY | BLOCKED | Phenology provenance/applicability, target migration rehearsal and deployment operational checks remain. |
| THESIS_EVIDENCE_READY | YES, bounded claims | Distinguish implementation, wiring, controlled runtime and production status as frozen. |

| Production prerequisite | Current state | Exit criterion |
| --- | --- | --- |
| Phenology scientific parameters | BLOCKED_PARAMETER_PROVENANCE; transplant applicability also blocked | Traceable production variety parameter sources, qualified scientific confirmation and validated scope; no fixture promotion |
| Secrets | Reference-only config and redaction tested | Provision real target secrets through existing protected environment/secret store; verify redaction and rotation without printing values |
| Migrations | 0014 code gate fixed; SQLite checks pass | Isolated target PostgreSQL/PostGIS empty/upgrade rehearsal, backup and restore, then separately authorized production migration |
| Source pins | Canonical latest 0afac40 recorded; Agent code commit recorded | Deploy exact reviewed artifact and clean native entrypoint hashes; verify manifests at startup |
| Native service identity | Existing controlled identities verified | Check advertised commit/entrypoint/process identity against target pins; never run from dirty Canonical root |
| STAC provider | External 502 in latest native evidence | Provider availability proof before enabling auto-STAC production promise; upload remains separately usable |
| VisualCrossing | First single/batch PASS; later fresh quota 429 | Budget/quota and strict full daily coverage in the authorized target scope |
| Artifact storage | Controlled reads/checksums pass | Persistent writable root, ownership/permissions, atomicity/concurrency policy, retention and backups |
| M3M machine package | Owner review pending | Artifact owner accepts package semantics/layout; no machinery dispatch without receipt |
| Rollback | Source and storage identity retained | Rehearsed code rollback with schema compatibility; never delete ledger/authority evidence |
| Health checks / ports | Contracts and local harness checked | Target bind/ingress/TLS/health checks and auth configuration; fixture ports never deployed |
| Logs / observability | Selected logs clean; public errors redacted | Target logging policy and operational verification for provider failures and interrupted submissions |

Production cannot be declared ready merely because the five native cores once returned results. No deployment action is authorized or performed by this report. After this audit stop feature development; next recommended action is the isolated release-operations rehearsal and scientific authority closure, with no blocker bypass.
