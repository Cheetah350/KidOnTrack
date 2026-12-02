# Superseded continuation record

> **Historical development record — not an active instruction.** This document describes a previous internal development stage. Old branches, pull requests, commits, CI runs and artifacts were not transferred to this repository. Historical results are not validation of the current RC1 snapshot. Follow `AGENTS.md` and the current RC1 specification; CI remains manual and must not run without owner approval.

For the later eight-module continuation (schema 13), see [RC-8-MODULES.md](RC-8-MODULES.md). The following record describes the earlier schema-10 checkpoint.

---

# Independent continuation of KidOnTrack RC — December 2026

Branch: review/codex-pr1-hardening; PR #2. The main branch, Codex PR #1 and WIP branch are untouched. No production deployment.

## Verified commits

| Commit | Scope | Hosted proof |
|---|---|---|
| ca82d8f | Consolidation of dev2 and Codex; schema 7 | 54 Python tests; all three jobs passed (historical evidence, not transferred) |
| 4c2fcca | Effective occurrence editing, cancellation, restoration, translated UI; schema 8 | 59 tests; real Chromium edit/cancel/restore, Docker and Android passed (historical evidence, not transferred) |
| ac98306 | Once per continuous custody period; schema 9 | 63 tests; all three jobs passed (historical evidence, not transferred) |
| 13abef1 | Explicit review and acceptance of provider holiday changes; schema 10 | 66 Python tests; browser/OCR, Docker and Android passed (historical evidence, not transferred) |
| df706fc | Synthetic V5 source/runtime rollback and five-device container load tests in CI | Run (historical evidence, not transferred); inspect results separately. |

## Technical decisions and remaining constraints

- An event exception retains the original series ID, civil date, household, child, kind and timezone. Optimistic revision prevents stale edits. Cancelled or changed exceptions can be restored by an administrator. Holiday source changes use a separate review flow. Past exceptions remain read-only; series recurrence/identity changes are restricted if exceptions exist. Moving an occurrence to a new date, full series history reconstruction, and co-parent exception editing are not implemented.
- One completion per continuous effective custody period uses individual-mode tasks with a time anchor. Uncompleted daily items are superseded by later pending items in the same period; completed records are retained. Conflict/gap suppresses an assignment. A home filter may restrict the task to one household. Tests include adjacent rules, completion/undo, reappearance and spring DST.
- Provider changes retain local state until explicit acceptance of a current observation. Upcoming holidays may be adjusted, archived or restored when the source reappears. Custody rules are not rewritten; school-derived anchors and pending tasks are recalculated. Preview flags affected custody and stays. Holidays in progress or past require manual review; official alternative-source adapters and linked vacation split reconciliation remain open.
- Schema 10 adds holiday observations and source-missing status; schema 8 added event overrides, schema 9 custody snapshots. The divergent experimental V6 occurrence database remains deliberately rejected. Use a pre-upgrade backup for rollback, never an in-place downgrade.
- CI load fixture uses four children, alternating homes, 32 tasks, 20 school series, five concurrent clients. Only a modern AMD64 runner and synthetic data; no claim about Atom D2701 performance. The rollback test checks the actual previous V5 source with the CI Python environment, not the physical NAS or historical container image.
- Continue pending official school calendar adapters, recurrence/history refinements, OCR timetable conversion, longer offline planning, bidirectional integrations and rewards. Physical push and Android/iOS, iOS Xcode/signature, NAS compatibility and final security/load checks are separate release gates. Do not mark the entire specification complete.

All changes are in PR #2. Inspect latest CI before merge; keep production untouched.
