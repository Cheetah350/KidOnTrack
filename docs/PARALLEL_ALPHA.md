# KidOnTrack 0.9.0a1 — parallel development snapshot

> **Historical development record — not an active instruction.** This document describes a previous internal development stage. Old branches, pull requests, commits, CI runs and artifacts were not transferred to this repository. Historical results are not validation of the current RC1 snapshot. Follow `AGENTS.md` and the current RC1 specification; CI remains manual and must not run without owner approval.

**Not a full 0.9.0 beta and not ready for deployment.** This is an independently developed working slice from the exact Codex Starter 0.1.2 archive. It is not a copy of the active Cloud branch. No GitHub write, merge, production access, or real child data was used. Keep Cloud development separate and review the diff before selectively integrating.

## Run (isolated test data)

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --only-binary=:all: -r requirements.txt -c requirements-validated.txt -r requirements-dev.txt
bash scripts/check.sh
python -m playwright install --with-deps chromium
CHROMIUM="$(python -c 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()')" python tests/browser_smoke.py
```

For a local manual test, use a fresh temporary data folder, loopback only, and synthetic account; secure-cookie override **only** for this isolated HTTP development server, never in production:

```bash
export MYROUTINE_DATA="$(mktemp -d)"
export MYROUTINE_SECURE_COOKIE=false
python -m kidontrack.cli init-admin --username admin --name Demo
python -m uvicorn kidontrack.app:app --host 127.0.0.1 --port 8080 --workers 1
```

Open http://127.0.0.1:8080, create a synthetic child, choose Agenda, create a home and custody rule, then create an event. Dates and rules have no assumed default custody. For Monday 16:00 through the following Monday 08:00, use weekly frequency, interval 2, Monday start and end-day-offset 7. Configure the complementary intervals explicitly; gaps are not assigned automatically. The child sees only their own agenda, and can check equipment items. Existing daily tasks can be assigned a context using the Agenda admin panel. Times in the agenda are rendered in the browser's timezone. In a nonexistent DST clock interval the occurrence is omitted (warning UI still needed); ambiguous repeated clock hour uses first fold.

CSV header `title,date,start,end` (optional `kind,material,end_day_offset`); comma-separated, equipment separated by vertical bars; maximum 500 rows. Preview, then confirm. Exact duplicates are skipped. Holiday import uses explicit country and school group, cached provider results, preview and human confirmation. OpenHolidays API / ODbL attribution: https://www.openholidaysapi.org/. No personal data in provider query. No automated change of custody or cancellation of school events. Cache is 7 days, refresh on request only. No official holiday source response was retrieved in this sandbox; tests mock the response. Confirmed imports currently become ordinary events, not linked to external IDs; source-change reconciliation is **not** complete.

## Migration and rollback

The new code extends schema 3 to schema 4 with additive tables. The migration and restore support schema 1–4; old tests check v1 fixture and restoring a v4 backup. Do not mount a real database for this preview. A future real upgrade must use a consistent SQLite backup before the schema change and restore it using the original version if rolling back. Old versions reject schema 4. There is no downgrade in place. Do not run two releases on the same DB. The new image name is `kidontrack:0.9.0a1`; image is **not built** here. Existing Compose security and memory cap unchanged.

## Evidence and gaps by roadmap

| Phase | Current evidence | Outstanding |
|---|---|---|
| 0.1.2 | Existing 14 regression tests replayed; QR/auth/locales unchanged; updated schema/version assertions only. | Real PWA pairing and deployment, device tests. |
| 0.2.0 | Recurrence once/daily/weekly/monthly ordinal/yearly, explicit anchor, exclusions; timed multi-day custody, priority, conflict/gap lookup; per-child agenda, date range presets, event CRUD, prep/departure, material, contextual task filter, child-level authorization; tested. | Per-parent/per-home permissions (all existing admins retain full authority), immutable custody/event history, edit custody with historical versioning, relative school-start custody boundaries and fallback, preview full year of custody gaps, stable rotation under contextual membership changes, family merged/grid calendar, per-context travel overrides, task recurrence extension, relative tasks, transport conflicts. |
| 0.2.1 | Manual holiday/public holiday/camp/trip/stage event types; preview/cache OpenHolidays and CSV; explicit priority special custody; cache failure test. | Actual provider validation, group discovery, persistent school profiles, scheduled sync, provenance and external-ID reconciliation, source changes/official adapters, school absence override, holiday splitting, temporary routines, separate physical presence rules. |
| 0.2.2 | Existing 60 task models, 26 subjects, 61 SVGs; added colored agenda cards and four locale resources, custom catalog API + basic add/edit UI. | Full integrated editable system library, material links, drag/drop, icons picker, avatars/palettes, accessibility visual audit, translations of all new errors. |
| 0.3.0 | Multiple calculated timestamps for preparation reminders displayed as calculated only. | Push transport, subscriptions, scheduling persistence, deduplication/retries, quiet hours, snooze, cancellation, sounds and timers. No notification delivery. |
| 0.4.0 | CSV import with validation/confirmation/exact dedup, ICS export, per-event material and packing completion. | ICS import, OCR, PDF/Word/Excel, review of conflicts, subject-to-material mapping, generated next-day lists. |
| 0.5.0 | Baseline PWA shell version updated; no personal API caching. | Offline data/queue and conflict sync, signed native Android/iOS, widgets and local notifications. |
| 0.6.0 | Individual task stats over 30 days, no leaderboard, ICS export. | Transport, notes/help, external calendar sync, APIs/webhooks beyond existing, extra languages, opt-in gamification. |
| 0.9.0 | Additive schema, inherited backup, CI configured, tests; working local commit. | Browser execution, actual pinned runtime dependencies, security/privacy/licence audits, container build, resource measurement, hardware compatibility, complete requirements coverage, beta user testing. |

## Actual executed validation

- `python -m pytest -q tests`: 21 passed (14 baseline + 7 new tests, including migration fixture and restored backup, authorization, custody, ordinal/DST, agenda/packing/export, contextual tasks/catalog, CSV preview/dedup, holiday cache and translation key check).
- `node --check` for app.js, planner.js, sw.js and `compileall`: passed.
- Browser smoke launched; Chromium rejected local URL with `net::ERR_BLOCKED_BY_ADMINISTRATOR` before rendering. Browser test extended with an agenda scenario, **not executed successfully**. No screenshots claimed.
- Local global pip check reported an unrelated moviepy/Pillow conflict; local runtime differs from pinned versions. CI installation with pinned dependencies, actual Docker/Podman image build and 256 MiB enforcement are **not executed**. No Docker or Podman executable in sandbox.
- Known limitations include hard-coded fallback English errors in new planner API, bounded dates 1900–2200, material checks keyed by event/date/item text, custody delete not versioned, no production security audit. Code is a candidate for review, not approved for real family data.
