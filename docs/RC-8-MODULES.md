# KidOnTrack RC — eight-module continuation

> **Historical development record — not an active instruction.** This document describes a previous internal development stage. Old branches, pull requests, commits, CI runs and artifacts were not transferred to this repository. Historical results are not validation of the current RC1 snapshot. Follow `AGENTS.md` and the current RC1 specification; CI remains manual and must not run without owner approval.

All changes are on review/codex-pr1-hardening, draft PR #2. No merge to main, deployment, NAS access or unrelated private services changes. Only synthetic CI data used. SQLite schema 13. This is a development candidate, not an assertion that the full specification or device acceptance is complete.

## Implemented and limits

| Module | Implementation | Remaining acceptance |
|---|---|---|
| Official school calendars | FWB compulsory-school ICS discovery/parser; Flanders official HTML; German-speaking community official tables; French education open-data API. Authority/year validation, bounded requests, shared cache, provenance, fail closed. Existing OpenHolidays remains default. | Fixtures, not live API certification. FWB direct site verification blocked; HTML structures and future publication windows can change. No automatic source migration when prior links exist; missing records in alternative sources are not taken as deletion. |
| Vacation custody changes | A holiday-linked pair of future custody rules retains IDs. Date change flags the plan; preview within a rollback savepoint checks effective conflicts, then explicit revision confirmation replaces rules. | Existing manual rules not auto-adopted; past/started or manually edited rules are blocked. Archived holidays flag review; removal is manual. |
| Timetable OCR | Local Tesseract TSV word geometry recognizes weekday headings and start/end rows, editable text table, preview before import, weekly/alternating weeks, subject material matching. | Conservative single-page grids, explicit time labels and recognizable headings; complex layouts, scans and multilingual recognition require real-document acceptance. |
| Offline | Optional paired-child cache of 1/3/7 days, day chooser, agenda/material, current-day task operation queue and revision checks. | Future dates read-only; cache contains private data in browser storage, clear on reconnect/revocation. Revocation cannot instantly erase a disconnected device; longer retention is opt-in. |
| Google / Outlook | OAuth confidential web client with PKCE and session-bound one-use state; Fernet-encrypted access/refresh tokens. Select a local or remote event, preview differences/conflict, confirm push/pull. Provider version checked before write, If-Match on update, stable create key. | Synthetic provider tests only; real consent, token refresh and API behavior need registered apps and explicit user consent. Not scheduled/bulk recurrence sync. No attendees, invitations, meetings, all-day or past events; no remote deletion. A provider write and local SQLite commit cannot be atomic; inspect provider on uncertain results before retrying. |
| Rewards | Optional individual completion milestone, title/reward/date/target, request and grant, no negative points/rankings. Granted milestones retained. | Family acceptance and accessibility checks on real devices. |
| Series history | Append-only snapshots from migration, including series changes and cancellation/restoration exceptions. Read-only reconstruction by revision. | Cannot reconstruct unknown older revisions, custody, linked tasks, material or other settings from this history alone. |
| UI | Grouped daily/planning/personal/admin tools, touch-friendly actions, responsive controls and localized FR/NL/EN/DE labels. | Real phones, accessibility review and translations still need independent validation. |

## Verified checkpoints

- 07edd69: 72 tests, full CI (historical evidence, not transferred), schema 11, exact V5 rollback.
- 9b4c6af: full CI (historical evidence, not transferred), geometry parser and longer offline cache.
- 78aa657: 76 tests, full CI (historical evidence, not transferred), schema 12, rewards/history/ergonomics.
- cf353e9: 79 tests, full CI (historical evidence, not transferred), schema 13, Google OAuth round trip mocked, Outlook mapping, sanitized backups, rollback V5 -> V13 -> V5. Container on hosted AMD64: 42.97 MiB idle, 0.12% CPU sample; 111 requests / 5 concurrent clients, 48.46 MiB sampled maximum, p95 185.53 ms. Not an Atom D2701 measurement.
- 2973f49: added Microsoft OAuth mock round trip, UI tests and identifier hardening; browser test first failed on two identically labelled navigation links. Fix scopes locator to navigation element. Inspect current CI for new verification, do not infer success from older commits.

## Optional Google / Outlook configuration (disabled by default)

See [CALENDAR-OAUTH.md](CALENDAR-OAUTH.md). No credentials or real accounts were used or created.

## Release gates

Physical NAS CPU architecture and dependency compatibility, long-duration load, physical push and PWA, Android devices, iOS compilation/signing, and real provider tests. Back up the current database before migrating; rollback restores the pre-upgrade backup and old binary, not a downgrade of a migrated database. Web backup removes OAuth connections and links; restore invalidates them. Keep HTTPS private and continue using the existing single container and resource limits.

The CI is a hosted AMD64 runner, not production hardware. Check the exact current commit's Actions before approving PR #2.
