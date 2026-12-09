# RC1 — Devel 18 functional finalization, 2026-12-09

## Verified baseline, not candidate evidence

Exact remote base `684934fb0da9451430357a5e4506c25c5e8857c8`: five mandatory workflows and nine jobs successful, 951 pytest tests. [Main](https://github.com/Cheetah350/KidOnTrack/actions/runs/48295085646), [Windows](https://github.com/Cheetah350/KidOnTrack/actions/runs/48295085620), [security](https://github.com/Cheetah350/KidOnTrack/actions/runs/48295085595), [ARM64](https://github.com/Cheetah350/KidOnTrack/actions/runs/48295085671), [source](https://github.com/Cheetah350/KidOnTrack/actions/runs/48295085594). D01–D04 regression coverage passes; D05 logs explicitly confirm revoked profile locked after offline restart, wrong-account association refused, same-account intent preserved without replay, unsaved admin draft absent. Native Apple remains deferred by owner; physical Apple PWA remains mandatory. AMD64 70.29 MiB/207.70 ms p95, ARM64 70.04 MiB/312.06 ms p95 on CI; ARM latency varies, physical NAS measurement required. Independent closure of the Astra findings remains open.

## Candidate implementation and limits

| Requirement | Implementation / decision | Evidence / remaining qualification |
| --- | --- | --- |
| A14 | Stay-specific task requires exactly one assigned child and a time anchor, also on later task edits. | `test_stay_links.py` exercises invalid assignments and overnight custody, normal routines and replacement. Complex recurrence/custody boundary matrix remains to be qualified. |
| A15 | Explicit `parent_stay_id` on a one-off activity, appointment, homework, exam or personal event within a one-off camp/trip of the same child and household. No implicit overlap linking or nested stays. Parent-only online edit; scoped co-parent mutation cannot detach a link. Parent visibility, cancellation, archive, conversion and effective dates gate subevent visibility. Preserve history and existing event IDs; sibling/unrelated conflicts remain; parent-child occupancy is expected. Legacy edit omitting the field preserves the link. | `test_stay_links.py`: UTC containment, scope, archive/cancel/restore, invalid parent, stale readiness/legacy packing and structured checklist grants, stale batch preview, synthetic reminder cancellation. Recurring subevent links not implemented; parent-linked activity hidden outside effective stay, not deleted. Browser and physical acceptance remain. |
| A17 | Manual per-language title, description and step labels via revision-checked full-parent API and editor. Original step keys, task IDs and completed snapshots retained. Variant tied to source text; stale translation preserved for reconfirmation but not rendered. 409 on stale admin revision, 413 above aggregate 4096 UTF-8 bytes. Cache budget fallback removes optional variant payload with explicit warning, not queue or stable identity. No family data sent to external translation services. | `test_task_text.py`: role/child isolation, stable identity, offline replay, completed history, legacy writes, Unicode bound, source change and fallback. Browser scenario added (not run to completion). Event/note free-text variants and copying translated task templates still open. |
| A18 | Parameterized generic push snooze label preserves all 34 existing ten-minute strings exactly; no private content in the new label. Localized day counts use Intl plural and number formatting for EN/FR/NL/DE; explicit English fallback for new beta labels. | All-language parameter test, existing synthetic bilingual reminder tests; general message/plural coverage and real push qualification remain. |
| Q5 | 11 new keys in all 34 dictionaries. Primary language labels authored for this increment, beta labels for new text explicitly use English fallback. | 34 languages, 33,456 entries, zero structural errors/review flags. Not native-speaker review or comprehensive editorial acceptance. |

## Actual local tests

104 distinct pytest passed in four non-overlapping selections:

- 14: `tests/test_stay_links.py tests/test_task_text.py tests/test_offline_readiness.py` (8 new tests).
- 42: `tests/test_astra_differential.py tests/test_occurrence_edits.py tests/test_event_checklists.py tests/test_packing_batch_core.py tests/test_custody_tasks.py`.
- 11: `tests/test_offline_window.py -k 'readiness or scoped or checklist or projection or safe_replay'`.
- 37: `tests/test_localization.py tests/test_routine_localization.py tests/test_family_calendar_localization.py tests/test_spec_acceptance.py -k 'not test_family_scale_shared_individual_and_isolation and not group_stay'`.

Earlier overlapping runs not counted. Python compilation and Node syntax checks on changed runtime passed. `node tests/locale_runtime.cjs`, `node tests/offline_queue_contracts.cjs`, `node tests/offline_structured.cjs` passed. `python scripts/audit_localization.py --output ...` passed. Real Chromium audit started locally but failed at initial loopback navigation (`net::ERR_BLOCKED_BY_ADMINISTRATOR`), before new scenario. No test weakened; exact candidate CI required. Local dependencies do not fully match pins; no complete local suite claimed.

## Compatibility and residual risk

No schema migration: new optional event and task options properties use existing JSON. Older clients omit the optional link; legacy option writes preserve variant storage. Readiness and packing revisions now include parent history; legacy signed packing capabilities issued before this change may conflict rather than silently apply, and should be refreshed after reconnect; offline queue is preserved. No production key, deployment, release, or RC2 change. A14/A15/A17/A18 and Q5 remain open until all acceptance criteria, missing functionality and qualifications are completed; no requirements deferred. Q6/Q8 signing/distribution, licences, independent closure and physical gates remain open.
