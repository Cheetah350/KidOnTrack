# RC1 — H02-01 physical contention, Devel 33 correction candidate

## Confirmed physical incident (P1)

The independent Devel 32 counter-verification accepted technical freeze on `f6328e2e38e2ff9c881d8eea90a8057eae8ace8d`, tree `af0a45903ff804639fe018e50be87a835213fc8a`: D31-01/02/03 closed, Android historical incident no longer a freeze blocker, 60 targeted pytest and Node queue contract passed. This does not certify publication. All five automatic workflows on that base succeeded, 1066 pytest, 10 executed jobs. The human operator subsequently verified the AMD64 image on the required DS1513+ (Atom D2701, x86_64 without SSE4/AVX, kernel 3.10.108, Docker 20.10.3, Compose 1.28.5, AUFS/cgroup v1). H01 import/start/restart/health, 256 MiB configured limit and SQLite integrity/FK checks passed on that exact base. Development test signature, no production signature. No agent access to the NAS.

H02 idle: 31 samples, 950 seconds, raw Docker CPU mean 0.415%, median 0.44%, p95 0.50%, max 0.53%; RAM 50.73–50.80 MiB. H02 isolated synthetic 30-minute benchmark with 10 children present throughout, 80 tasks, 50 school series, alternating households and concurrent parent 90-day agenda:

| Active children (+ parent) | Completed requests | Duration (s) | p50 ms | p95 ms | max ms |
|---:|---:|---:|---:|---:|---:|
| 1 | 184 | 450 | 414.55 | 7381.01 | 8461.91 |
| 2 | 299 | 450 | 509.44 | 7298.26 | 8350.17 |
| 5 | 644 | 450.01 | 580.89 | 8830.44 | 11292.58 |
| 10 | incomplete | incomplete | — | — | HTTP 500 |

Peak sampled RAM 81.82 MiB, CPU 192.15% raw Docker (not normalized to entire host). Healthy, no OOM, no unexpected restart, SQLite integrity_check ok and zero FK violations. Block IO counters unavailable/unreliable on target. Latencies include local verified TLS proxy and client on same legacy CPU. All 10 children are present in every phase. No pass for incomplete 11-device test or client OCR/PDF.

At 2026-12-13 21:01:05 UTC three server traces show `app.py:399 complete -> db.py:35 BEGIN IMMEDIATE -> sqlite3.OperationalError: database is locked`. The requests failed before acquiring the writer. This proves contention, not the identity of the specific lock holder. Benchmark alternates ordinary Task 1 completion/undo. Old undo globally refreshed every current/future materialized task within the write transaction; custody completion also did global work. Both offline replay routes repeated equivalent global refreshes. Four deterministic counter-tests on the exact archived base fail (ordinary undo, custody completion, safe replay undo, fixed-bound agenda computation); do not claim a local reproduction of the precise timing of the physical incident.

## Correction

- `db.sync_completion`: ordinary undo rematerializes only today's affected task definition, including all its slots; custody completion/undo rematerializes the affected definition across all applicable materialized future days. Preserve completed snapshots, live policy and undo nonce, IDs, scope, archive flags, checklist state, past snapshots and global materialization markers. Global administrative/rollover refresh remains unchanged.
- Online completion, legacy offline sync, safe replay undo/custody/personal creation use targeted refreshes. Safe replay retains original batch timing and atomicity with receipts; refresh sets are local to the transaction. No authorization format or migration change.
- `db.tx`: only SQLITE_BUSY during BEGIN IMMEDIATE raises the dedicated admission error. HTTP 503 with Retry-After and no-store, categorical log, no mutation or false receipt; no automatic server-side replay. Existing 10 s SQLite timeout unchanged. Other errors are not disguised as admission timeouts.
- Agenda fixed-rule bounds reuse only within an agenda projection, cap 4096 entries; no global or cross-child cache, no memo of school-relative bounds. Existing rule evaluation, civil time/DST and scope preserved.
- CI load profile preserves existing custody witness, adds synchronized repeated ordinary completion/undo for ten child devices, checks exact resulting owner/state each iteration, plus original concurrent parent overlay and 90-day agenda.

## Developer verification

Exact Devel 32 source artifact 16415402111 outer SHA256 `1c0c656c740dc1927d32ec38d346bf41536faf263c6e5b7c379bded25378ea37`; COMMIT and internal archive checksum verified; original edited source blobs match GitHub. All seven candidate technical blobs match local files. 92 distinct targeted pytest passed: 11 (8 H02 tests and three online auth/history/personal cases), 24 (custody, compact agenda, task freshness/migration, D31-01), 25 (offline window), 32 (Astra final, extended/legacy, independent review, device sync). Node offline_queue_contracts passed; Python compilation passed. Earlier combined suites interrupted at local execution limit; do not count partial dots. The local Python/library versions differ from locked CI. No local Docker or native build claimed.

Local rollback-isolated microbenchmark, synthetic 10 children/80 tasks/2400 occurrences on 30 materialized days, 3 runs each with SQL trace: global refresh 48,893 traced statements each, median 666.512 ms; scoped ordinary refresh 28 statements each, median 4.083 ms. This measures refresh only on developer environment, not NAS/API latency. Fixed-rule memo test eliminates repeated date-bound resolutions (baseline 445 calls for 13 unique dates); same 3250-event full agenda projection with memo disabled/enabled in a separate local single-run comparison, 497.472 vs 436.540 ms. Exact equality checked. Do not extrapolate ratios to physical p95.

New tests force a real separate SQLite writer lock with a short test-only busy timeout; online and safe replay receive 503, no completion or receipt, same intention succeeds after lock release and exact receipt remains idempotent. Ten concurrent child actors, 80 tasks and 30 materialized days, four synchronized toggles each; no unrelated refresh and database integrity passes. Old G/S and D31 checks rerun in targeted suites. Production timeout is not changed. CI actual container stress still pending.

## Gates

H02-01 remains P1 until corrected exact candidate passes five CI workflows and a physical test of the same or greater load without any 500/503, OOM, data error or unexpected restart; compare per-route latency and original p95, and confirm ordinary-family responsiveness. H01 and idle results refer only to Devel 32; repeat identity, import/start/restart/health/integrity and idle sample on the new image. Preserve old synthetic test DB and evidence separately, use a fresh isolated fixture for rerun; no destructive migration or modification of existing services. Measure OCR/PDF separately. Preserve prior independent findings and request targeted differential review only if needed; no new general audit. All H03–H05/H07–H12 obligations remain. No production keys, fees, publication, deployment, or RC2 change.
