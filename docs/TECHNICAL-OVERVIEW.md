# Technical overview — v0.9RC1

> **Evidence scope:** results from earlier internal development stages are historical and were not transferred with the Git history. They do not establish validation of the current RC1 commit. CI remains paused pending owner approval.

[English home](../README.md) · [Accueil français](../README.fr.md) · [Installation](INSTALL.md)

For system administrators and contributors. The parent-facing overview lives on the repository home page. The public repository has no RC1 tag yet. Tag and installation packages will identify the exact accepted commit after validation; any published tag must remain immutable.

## Features

### Daily routines and growing independence

- Morning, evening and custom routines; one-time and recurring tasks; due times and priorities.
- Individual, shared and rotating assignments, contextual tasks and completion history.
- Editable catalog, 60 built-in task models and 26 school subjects, with equipment checklists and optional subtasks.
- Personal tasks, focus mode, timer, progress, notes/help requests and optional personal milestones. No family leaderboard or automatic penalties.

### Family calendars and shared custody

- Day, week, month and year calendar views; school lessons, appointments, sports, trips, camps and other events.
- Per-child households, time-aware custody rules, alternating weeks, monthly weekday rules and explicit exceptions.
- Preparation and departure times, transport details, context-sensitive tasks, overlap previews and occurrence-level changes.
- Holiday-aware planning, school-year profiles and published calendar snapshots where available. Imported dates do not silently rewrite custody rules.
- Household filtering and matching ICS export; shared calendar events remain visible when filtering.
- Per-child and explicitly scoped co-parent permissions. Full administrators manage a single family instance.

### School, equipment and imports

- Timetables, subjects, school holidays, homework and exams.
- Tomorrow's equipment, subject-specific materials and event packing lists.
- CSV, ICS, Excel and Word imports; bounded PDF text extraction and browser-local OCR for supported timetable formats.
- Preview and confirm imports before applying changes. OCR and complex documents require review; the importer supports a documented subset of calendar recurrence and document formats.

### Notifications, mobile access and offline mode

Development architecture and current boundaries: [Offline-first and Windows](OFFLINE-FIRST-WINDOWS.md). The active RC1 child protocol uses a 30-day window; the original tagged artifact and older legacy cache retain their documented behavior. Windows prototypes are not yet user-ready installers.

- Conditional reminders, quiet hours, snooze, ready/departed acknowledgements, and persistent delivery queue.
- Private HTTPS web app installable as a Progressive Web App (PWA) on compatible browsers.
- One-use device invitation/QR with revocable child association. No child password required for paired access.
- Optional offline snapshots of 1, 3 or 7 days, with current-day task synchronization and conflict checks. Revocation of a disconnected device can only be checked after reconnection or expiry.
- Android WebView client with local reminders and widgets, Windows native client, and installable PWA including iPhone/iPad as RC1 targets. The native iOS WKWebView implementation is retained for RC2; development builds are not signed distribution releases.

### Privacy, localization and optional services

- Local SQLite database, one backend worker, private HTTPS and scoped accounts; no compulsory cloud platform.
- Optional household weather with Open-Meteo: town-level coordinates only, no GPS.
- Optional school-calendar providers, ICS feeds, calendar export and explicitly confirmed selected-event Google/Outlook synchronization. External providers are not required for the core organizer.
- 34 selectable languages: English, French, Dutch and German are the baseline packs; 30 additional European-language packs remain beta with deliberate English fallbacks. Eight problematic packs were retired. Independent semantic review remains pending. Historical release evidence below refers to the original tagged build.
- Local icons and OCR assets; no runtime CDN requirement for the core interface. Web Push and opt-in integrations require their respective external services.
- Backup, restore, versioned database migrations and automated access-control tests.

## Installation

**RC1 is intended for controlled testing with synthetic or non-sensitive data.** Before migrating an existing installation, make and verify a protected backup. Do not expose this candidate directly to the public Internet.

### Fresh test installation on an AMD64 Linux host

Clone the private repository (authorized access required) and check out the v0.9RC1 tag. The commands below assume a fresh checkout of RC1 and a new test data directory.

```bash
docker build --platform linux/amd64 -t kidontrack:0.9.0-rc1 .
cp .env.example .env
chmod 600 .env
mkdir -m 700 data
sudo chown 10001:10001 data
```

Set `MYROUTINE_ORIGIN` in `.env` to the exact private HTTPS browser origin, without a trailing slash. Leave the loopback binding and secure cookies enabled. Configure a trusted HTTPS reverse proxy or private VPN access before signing in.

```bash
docker compose run --rm --no-deps kidontrack \
  python -m kidontrack.cli init-admin --username admin --name Parent
docker compose up -d
docker compose ps
curl -fsS http://127.0.0.1:8088/api/health
```

The initialization command prompts for an administrator password; do not put it in a shell command or commit it. The health endpoint should report `status: ok` and version `0.9.0-rc1`.

For Compose v1, use `docker-compose` instead of `docker compose`. For an older NAS, build the AMD64 image on a separate machine and transfer a Docker archive rather than installing build tools on the NAS.

See the full [RC1 installation, migration and rollback guide](INSTALL-RC1.md), including the Podman-to-Docker archive workflow and the private HTTPS requirements.

## Requirements

| Component | Requirements / status |
|---|---|
| Server architecture | Linux AMD64 (x86-64); hosted AMD64 builds and tests verified. ARM64 and other architectures not certified. |
| Runtime | Docker and Compose, one container and one Uvicorn worker, Python 3.13 Bookworm runtime, SQLite. Node 22 is a build-stage dependency for browser OCR assets, not a second runtime service. |
| Memory | Compose sets a 256 MiB container limit and 128 MiB reservation. Hosted tests pass within the limit. Total host memory must also cover the OS, Docker and proxy; a 2 GiB NAS is the legacy design target, not a measured minimum. |
| Legacy NAS target | Synology DS1513+, Intel Atom D2701 (no SSE4/AVX), Linux 3.10.108, Docker 20.10.3, Compose 1.28.5, cgroups v1/AUFS. **RC1 physical compatibility remains unverified.** |
| Storage | Persistent writable local data directory for SQLite, plus space for image, OCR assets and protected backups. Avoid network-mounted live SQLite databases. |
| Networking | Private HTTPS, trusted certificate and authorized clients; default local bind 127.0.0.1:8088. No inbound public port needed. Internet only for builds, opted-in providers, push or remote private access. |
| Browser | Current browser supporting modern JavaScript, local storage and service workers; HTTPS for PWA/push. Chromium tests verified. Other browsers and physical devices still require acceptance. |
| Android | Native development client: Android 8.0+ (API 26), compile/target API 35, Java 17 and Gradle 8.9 for builds. Debug APK verified in CI. |
| iOS / iPadOS | RC1: Safari-installed PWA, physical/offline/Web Push acceptance pending. RC2: native app target iOS 16.4+, macOS/Xcode/XcodeGen, native association/migration, signed installation, App Group and widget tests remain pending. |

## Architecture

```mermaid
flowchart LR
    Client["Browser / PWA / native client"] -->|Private HTTPS| Proxy["Trusted private HTTPS endpoint"]
    Proxy --> Server["KidOnTrack\nFastAPI · one worker"]
    Server --> DB[("Local SQLite")]
    Server -. optional .-> Providers["Calendar / weather / push providers"]
    Client --> OCR["Local browser OCR"]
```

Server-side data remains in the persistent data directory. External requests are limited to explicitly enabled integrations and notification delivery. See [security and performance audit](SECURITY-PERFORMANCE-AUDIT.md) and [calendar OAuth configuration](CALENDAR-OAUTH.md).

## Release status

**v0.9RC1 — December 2, 2026.** The functional baseline (commit 74e790b (historical evidence, not transferred)) passed 199 Python tests, 341 explicit Chromium interactions, V5/V14-to-V15 migration and rollback, Android JVM/lint/debug build, iOS simulator checks and hosted AMD64 container checks. The structural localization inventory covered 31,752 entries with zero structural errors; this is not certification of every translation. Security scans reported no medium/high Bandit findings; documented low findings remain visible.

RC1 is a release candidate, not a production or public distribution certification. Physical NAS and device tests, real external provider acceptance, full linguistic review and some advanced planning features remain open. Database schema: V15.

[Release notes](RELEASE-RC1.md) · [Requirements coverage](FINAL-RC-COVERAGE.md) · [Physical acceptance checklist](PHYSICAL-ACCEPTANCE.md) · [Roadmap](ROADMAP.md) · [Changelog](../CHANGELOG.md)

## Development

The repository includes Python tests, Playwright/Chromium browser checks, native builds, security scans and reproducible source evidence. See [developer instructions](../AGENTS.md), [development workflow](AUTONOMOUS_DEVELOPMENT.md) and [localization guide](EUROPEAN-LOCALIZATION.md). Use synthetic data for all development and screenshots.

## License and credits

The repository is private; the project's public distribution license is not yet decided. Do not assume permission for public redistribution. Third-party components retain their own licenses. Font Awesome Free 6.7.2 icons are used under CC BY 4.0; see [icon attribution](../kidontrack/static/icons/LICENSE.txt). See the [school calendar documentation](MANUAL-SCHOOL-HOLIDAYS.md) and [weather documentation](WEATHER.md) for provider attribution.

<p align="center"><strong>KidOnTrack — Plan. Prepare. Remember.</strong></p>
