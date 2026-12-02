# Codex browser acceptance — schema 14 candidate

> **Historical development record — not an active instruction.** This document describes a previous internal development stage. Old branches, pull requests, commits, CI runs and artifacts were not transferred to this repository. Historical results are not validation of the current RC1 snapshot. Follow `AGENTS.md` and the current RC1 specification; CI remains manual and must not run without owner approval.

Work on the head of draft PR #2, branch review/codex-pr1-hardening. Fetch first; do not start from PR #1, main, an earlier archive or an old SHA. Read AGENTS.md and the current specification. No production data, credentials, NAS access, public service exposure, deployment, merge or publication. Use disposable synthetic accounts and a temporary SQLite database.

## Preflight

- Inspect latest CI on the actual head, including Python, JS, container and Android jobs.
- Run the repository's existing browser smoke and comprehensive Chromium suite using the documented CI commands. Preserve passing tests. Record exact head, versions, commands and results.
- Open the actual browser at desktop, tablet and mobile sizes. Check console, failed requests, keyboard, dialogs, overflow, navigation and refresh. Capture screenshots of critical flows; do not infer UI success from HTTP status alone.

## New school-calendar acceptance

- Parent opens Family tools → School calendars. Add an inclusive manual closure for two synthetic children; cancel preview, then confirm. Child sees the school closure; an ordinary school lesson is suppressed. Explicit school-during-holidays override shows the lesson; unrelated activities remain.
- Edit the future interval, archive it, check event history and ensure started/past periods remain protected by manual editor. Check optimistic conflict with two windows, duplicate skip and overlapping-date consent. Confirm custody rules are not silently changed, and linked plans flag review.
- Import the published Flemish copy (36 source periods, four school years 2026–27 to 2029–30), verify preview, attribution, cancellation and repeated import. Check no network is needed for this source.
- Upload a synthetic all-day FWB-style ICS and generic ICS with exclusive DTEND, accented text and folded lines. Confirm correct inclusive dates, no timed-event or unsupported recurrence conversion, clear error for invalid files. The user supplied the real FWB 2026–27 ICS and three PDFs. Check the FWB published-copy button, 32 intervals, coverage 2026-08-01 through 2029-07-31, correct July teaching-day boundaries and repeat import; compare against the supplied ICS without silently replacing its dates. See MANUAL-SCHOOL-HOLIDAYS.md.
- Check scoped parent and child cannot use the manual management API or see unauthorized children. Validate stale source refresh preserves existing calendar.

## Localization acceptance

- Read enabled locales from static/locales/manifest.json, never hard-code four. Verify the 24 EU languages and any additional enabled languages are selectable, persistent on reload and independently selected for two accounts.
- For each language verify login, parent tools, child daily routine, calendar, manual holiday dialogs, history, rewards, device pairing, catalog, settings, push and OAuth disabled/configured screen. Verify date/day names via browser Intl, Unicode glyphs and long labels. Check user-authored names and task titles are not sent to translation services or altered. Confirm offline shell still loads the selected locale.
- New languages are machine drafts marked beta; use docs/LOCALIZATION-REVIEW.json and check translations of destructive/security prompts especially. A complete key set is not proof of correct meaning. Correct obvious mistranslations; promotion to reviewed requires linguistic acceptance. Document any unresolved English fallback or text not translated.
- Check native resource builds are separately green; do not claim real iOS or Android device validation from Chromium.

## Regression and delivery

Repeat previous comprehensive browser tests (task/assignment CRUD, custody/holiday transitions, occurrence exceptions, series history, reward privacy, OCR synthetic image/scanned PDF/editable grid, offline 1/3/7-day view and current-day queued completion, device revocation, OAuth consent UI and provider mock). Fix reproducible defects, rerun affected tests and full regression. Report pass/fail by scenario with evidence, commits, screenshots and remaining issues. Do not remove features or weaken assertions merely to pass.

## Limits outside Chromium

FWB public-file input and a PDF-derived offline snapshot are available; automated live retrieval remains unverified; other live providers are not certified by fixtures. Real OAuth consent, real push delivery, physical Android/iOS behavior, iOS signing/build and Atom D2701 NAS compatibility/load are separate acceptance gates. Existing scope: current-day offline writes only, future days read-only; explicit selected-event OAuth sync, not bulk recurring/automatic sync; conservative local timetable OCR; historical reconstruction from captured revisions. Do not claim these broader features are implemented. The user asked for a browser-focused Codex campaign; these limitations are not hidden by that handoff.

## Automated extended audit

Run `python -m tests.browser_audit` after the existing smoke and release suites on a synthetic server. It exercises all installed locale selectors for parent and child, all top-level navigation and family tool sections, selected form opening/cancellation and real CRUD, school preview/commit/deduplication, custody confirmation, Unicode and literal HTML-like notes, theme, child completion/undo, and repeated timer start with a simulated clock. CI stores `browser-audit.json` with inventory and click records, including partial results on failure. This does not certify every possible dynamically generated button, device permission, physical delivery, external provider or every viewport/language combination. Inspect uncovered controls and add explicit expected-state tests; do not indiscriminately click destructive/external controls.
