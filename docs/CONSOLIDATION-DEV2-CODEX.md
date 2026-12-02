# Consolidation Codex RC + independent dev2

> **Historical development record — not an active instruction.** This document describes a previous internal development stage. Old branches, pull requests, commits, CI runs and artifacts were not transferred to this repository. Historical results are not validation of the current RC1 snapshot. Follow `AGENTS.md` and the current RC1 specification; CI remains manual and must not run without owner approval.

## Scope and evidence

- Base: Codex PR #1, commit 43669639431e359768797b28f2b700bd038eae2a, four commits and 44 passing Python tests on hosted CI. Preserve the browser/OCR, Android/iOS, grants and rolling school-calendar implementations from that branch.
- Source: independent dev2 audit archive and its regression tests (52 previously passed in a different environment). Port changes semantically rather than overwrite Codex files or reuse incompatible migrations.
- Hosted run 46764190421 (historical evidence, not transferred): all three jobs passed for a0df9f1.
- Hosted run 46764485048 (historical evidence, not transferred): all three jobs passed for 905063e; 52 Python tests, browser smoke, four languages, local OCR image/PDF, offline/revocation, calendar; container and Android build successful.
- Commit 8f107d2 adds the consolidated SQLite V7 migration, historical label snapshots, anchor-aware readiness, bounded snooze, materialized-day tracking, ICS EXDATE validation and feed type handling. The corresponding hosted run 46765031080 (historical evidence, not transferred) is pending when this report is written. Do not equate prior green CI with validation of this commit.

## Reconciliation of independent dev2 work

| Area | Consolidation decision |
|---|---|
| Tasks and custody | Refresh already materialized days; prevent linked-task reassignment; stable rotation across household eligibility and excluded dates. Preserve Codex's separate departure/preparation contexts and custody preview. |
| Catalogue and history | Stable custom keys, built-in overrides, preserve archived assignments, historical label snapshot, preserve Codex's frozen checklist rows. |
| Offline | Fingerprint visible occurrence, membership, checklist and snapshot; hash operation payload in persisted result; retain Codex's agenda/equipment offline support and 24h cache. Legacy clients without revision still use weaker timestamp comparison; unverifiable old operation IDs conflict. |
| Reminder engine | Offset-specific day windows, no duplicate agenda expansion per child, stale job revalidation, parent opt-out, ready flags bound to actual anchor time, snooze bounded by expiry. |
| Security and grants | Keep Codex's explicit parent_edit_grants and scoped endpoints, prohibit editing official calendar kinds, replace old login session, reject malformed endpoint ports; retain Codex's bounded request headers and staged restore. |
| Invitations | Configurable one-time validity (10 min default, UI 10 min/1h/6h/24h), durable device pairing unchanged. |
| School imports and feeds | CSV recurrence fields, strict EXDATE matching; keep Codex OCR/PDF and native Excel dates, classify external feed events as personal, optional forced school refresh without defeating shared cache by default. |
| CI | Pin Android setup action, install platform-tools instead of obsolete tools package, preserve Codex's dependency pins and browser/Android checks. |
| Recurrences | Preserve Codex's optimized COUNT calculation, adjusted rotation to exclude excluded dates. More edge cases remain to be tested. |

## Schema and rollback

Use schema 7 for the consolidation to distinguish independent dev2 V6 and the unmerged occurrence-edit V6 prototype. The V5 migration adds catalog_snapshot, anchor_time and materialized_days. The migration contains an adaptation path for the independent dev2 prototype (grants, step and operation metadata), but that path is not yet demonstrated on a genuine saved V6 database. A V6 WIP database containing event_overrides is deliberately rejected rather than silently ignore occurrence data. Do not install on real family data. Back up with the old binary before migration; rollback means old binary + pre-migration SQLite copy, not a downgrade of a migrated DB.

The WIP commit 0e6f5a1 remains separate, with known authorization and lifecycle issues. When completing it, adapt its migration to the consolidated schema, add tests before enabling the UI, and do not overwrite existing grants or reminder/history logic.

## Open acceptance criteria

- Finish effective occurrence editing/cancellation/restoration, history and permissions, including reminder/material/stay interactions.
- Once-per-custody tasks, official school-calendar adapters, holiday change acceptance, time-zone/DST and multi-device offline conflict scenarios.
- Actual old-binary rollback, physical Android/iOS and push, iOS Xcode/signing, resource load and Atom/DS1513+ validation.
- Full remaining roadmap including bidirectional calendar integration, enhanced OCR timetable recognition, longer offline planning, and configured rewards.
- Final review of local storage and secrets, dependency security, interface screenshots and all four languages.
- No production access, deployment or merge into main. All test data synthetic.

Continue from the consolidated branch, not the original 0.9.0-dev archive or PR #1 SHA. See the specification, roadmap and occurrence WIP handoff for binding requirements.
