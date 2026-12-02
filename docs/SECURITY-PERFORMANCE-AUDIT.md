# Security and performance review — 2026-12-02

Baseline: 873b8da, draft PR #2. Scope: source-level review of authentication, session and scoped-parent boundaries, request framing, document imports, SQLite queries, calendars/notifications and PWA presentation. Not a penetration test or external audit. No real data, NAS access or provider credentials.

## Findings and changes

| Finding | Change / evidence |
|---|---|
| XML declaration detection was a byte search, not encoding-aware | Parser-level DTD rejection, UTF-8/16 test matrix |
| ZIP could contain duplicate members; repeated shared-string references could allocate large CSV rows before checking output size | Reject ambiguity and bound accumulated text before serialization |
| Simultaneous document previews could multiply memory pressure | Single nonblocking import lock, 503 while busy, release on all exit paths |
| Bodyless routes could receive unnecessary request bodies; malformed configured pairing origin could throw | Reject unsupported framing/body and validate origin port |
| Old completed-task snapshots may still contain previously shipped model contamination | Display filter for known bad catalog labels; stored snapshots remain unchanged |
| Agenda repeatedly parsed identical custody rules and queried options/material | Per-call rule cache and per-series options/material; deterministic 90-day SQL test |
| Routine-neutral events were parsed for every task permission evaluation | Select only options explicitly marked suspend/replace |
| Conflict scan repeatedly sliced list and parsed dates | Precompute lookahead and stop once cap is reached |
| Occurrence list fetched membership IDs twice | Reuse the already returned member IDs; identical revision hash |

## Residual limitations

- Application is single-family per instance, not a multi-tenant SaaS. Scoped co-parent and child controls must be tested separately from administrator access.
- OAuth apply can hold SQLite write lock across bounded remote calls to preserve consistency; redesign needs a durable reconciliation protocol and cannot be treated as a trivial speed optimization.
- Request framing guards rely on compliant HTTP parser/reverse proxy, not a proof against arbitrary malformed ASGI messages. Use private HTTPS and a request-size limit at the proxy.
- No remote purge of disconnected devices is possible. Historical corrupted labels not matching known patterns may remain; review UI and avoid machine draft packs for children until validated.
- Dependency vulnerability scan, physical mobile security, native signing and DS1513+ CPU/RAM validation are separate acceptance gates. SQL counts are deterministic regressions, not measured speedup on the NAS. 
- Current CI results must be recorded separately; no test result is claimed by this document.

## Repeatable advisory and static scans

A separate hosted security workflow resolves the same Python runtime requirements into an isolated environment, records exact installed versions, queries the package advisory database with pip-audit, runs Bandit against the Python application, and audits the OCR npm lockfile. Reports are kept as CI artifacts even when the checks fail. No dependency is automatically upgraded, no vulnerability is silently ignored, and no scanner is installed on the NAS or included in the application container. Bandit reports are heuristics requiring triage; the workflow deliberately exposes medium/high findings rather than treating a passing functional CI as security certification. The workflow does not audit the OS image, Android transitive dependencies, iOS or live deployment. Only dependency names/versions are queried externally; no family data is used. Inspect the separate security run before claiming any result.

## Bandit triage — baseline 626bbba

All eight medium findings from run 46826214458 were inspected. No direct SQL injection path was established: both app queries selected fixed fragments, schema seed concatenated constants, credential deletion iterated fixed names, and option helper callers used internal literals. Nevertheless, all six flagged constructions were replaced with literal statements or a closed map of allowed table/key pairs. The schema seed and credential deletion retain their transaction and order. The nearby migration PRAGMA also now binds the table name. The two B314 findings referred to the same custom DTD-rejecting XML parser; existing regression tests had passed, but the scanner cannot prove that protection. Replaced with defusedxml 0.7.1, explicitly forbidding DTDs, entities and external references, retaining existing size limits and stable validation errors. The new dependency is pinned, pure Python, and included in runtime advisory scanning. Added regression tests for invalid option identifiers, data binding, all option stores, inactive routine permissions, and DTD rejection through the API. No scanner exclusions, no nosec annotations, no schema change. New CI must confirm results independently. Five low findings in the original full report remain outside the eight-medium gate and require separate review.

## Remaining low Bandit findings — final campaign

Inspected the full Bandit JSON artifact from 46843086460 (no exclusions, no scan errors). B105 at calendar_sync.py:18 and :20 matches the dictionary key "token", but its values are the documented public HTTPS token exchange endpoints of Google and Microsoft. They are not credentials; the actual OAuth client secrets and tokens are passed separately. B404 at family.py:296 and B603 at :300 mark the intentional invocation of the local PDF extraction process. The argv is a fixed interpreter/module pair, no shell, and uploaded data enters only through stdin; output is bounded by the extractor's 500k-character limit, input 5 MB, 30 pages, RLIMIT_AS 110 MiB, RLIMIT_CPU 8/9 seconds and parent timeout 12 seconds. The lock prevents concurrent extraction. This is resource isolation, not a fully sandboxed untrusted-code boundary: the process has the server uid and inherited environment. Keep dependencies patched, retain the limits and do not claim a sandbox. No direct command injection demonstrated. All four warnings remain visible, not suppressed; the medium/high gate is unchanged.

General timed ICS import (document preview and external calendar feeds) now validates a single VCALENDAR envelope, component nesting, singleton fields, date types and duplicate recurrence rules; ignores nested VALARM and VTIMEZONE metadata, uses IANA timezones only, rejects cancelled or unrepresentable events rather than silently importing altered dates. Repeated EXDATE supported and interpreted in the event timezone. Entire malformed calendar fails before any event is persisted. New synthetic regressions; no schema change.

## Final campaign: packing reads and idle push

Previously one packing query per occurrence (90 for the 90-day daily lesson fixture). Now one query per 32-day block for each series with materials, 3–4 in that fixture, preserving checked values and override dates; empty-material occurrences do not query. Block memory is bounded by the date interval, not entire historical series. The push scheduler skips BEGIN IMMEDIATE if neither subscriptions nor an interrupted sending job exist. Regression tests instrument SQL and transaction modes; wall-clock and NAS CPU gains are not inferred from query counts. Schema unchanged.
