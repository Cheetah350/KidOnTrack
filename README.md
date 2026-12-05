<p align="center"><img src="docs/branding/kidontrack-logo.jpg" width="520" alt="KidOnTrack — Plan. Prepare. Remember."></p>
<p align="center">More independence for children. A little less to remember for parents.</p>
<p align="center"><b>English</b> · <a href="README.fr.md">Français</a></p>

<p align="center"><a href="#a-day-with-kidontrack">Discover the app</a> · <a href="#for-parents">For parents</a> · <a href="#getting-started">Get started</a></p>

**KidOnTrack v0.9RC1 — first release candidate** · Local-first family organizer

> **Development preview — not a stable release.** KidOnTrack v0.9RC1 is being prepared for its first release. Final platform acceptance, security validation and signed installation packages are pending. Use only synthetic data in an isolated test environment; do not rely on this candidate for real family schedules, reminders or backups.

KidOnTrack is a self-hosted, AGPL-3.0-only project. The availability of source code does not mean that an installable release has been validated. The active candidate source is on [release/v0.9RC1](https://github.com/Cheetah350/KidOnTrack/tree/release/v0.9RC1). See [development status and remaining acceptance checks](docs/RC1-PRIORITY-TRACKER.md).

Language support: 34 selectable languages (4 primary, 30 beta). Beta translations are partially reviewed, with English fallback for unreviewed sensitive text. Full linguistic and device validation is pending.

## A little help for everyday family life

Getting dressed, packing a schoolbag, remembering swimming kit, leaving on time… children have a lot to think about. KidOnTrack puts their routines, school and activities in one easy-to-read place, so they can learn to organize themselves at their own pace.

It is designed for children and teenagers, their parents and caregivers — including families who share custody between two homes.

<p align="center">
  <img src="docs/screenshots/child-today.png" width="30%" alt="Child's daily checklist">
  <img src="docs/screenshots/child-weather.png" width="30%" alt="Weather and next departure">
  <img src="docs/screenshots/child-rewards.png" width="30%" alt="Personal progress and rewards">
</p>
<p align="center"><em>Today's tasks, getting ready to leave, and personal milestones.</em></p>

## A day with KidOnTrack

### A smoother morning
Your child opens KidOnTrack and sees what needs to be done: breakfast, getting dressed, brushing teeth, packing the schoolbag. Each completed task can be ticked off. The optional weather display helps them choose what to wear.

| Know what's next | Prepare for tomorrow |
|:---:|:---:|
| <img src="docs/screenshots/child-weather.png" width="260" alt="Weather, departure time and daily tasks"> | <img src="docs/screenshots/child-offline.png" width="260" alt="Daily checklist, next lesson and equipment available offline"> |
| See the next activity and when it's time to leave. | Remember lessons, equipment and the things to bring. |

### Build independence, one step at a time
The focus mode, timer and personal goals help children tackle tasks in manageable steps. Families can choose whether to use rewards. Each child has their own progress — no leaderboard between siblings.

| Personal milestones | Use it your way |
|:---:|:---:|
| <img src="docs/screenshots/child-rewards.png" width="250" alt="Personal reward and progress screen"> | <img src="docs/screenshots/parent-mobile-dark.png" width="250" alt="Mobile dashboard in dark mode"> |
| Celebrate their own achievements. | A light or dark interface on phones, tablets and computers. |

## For parents

### One place to organize everyday life
Create routines, repeat tasks automatically, assign household chores, add activities and see how the day is going. Every child has their own workspace.

<img src="docs/screenshots/parent-dashboard.png" alt="Parent dashboard showing children's tasks and progress" width="100%">

### School, sports, weekends and two homes
Organize school timetables, holidays, appointments and activities in one calendar. Shared-custody families can set up separate homes, recurring custody arrangements and exceptions, so routines can follow the relevant household.

| Family calendar | School timetable |
|:---:|:---:|
| <a href="docs/screenshots/parent-calendar.png"><img src="docs/screenshots/parent-calendar.png" width="440" alt="Family calendar with activities and planning"></a> | <a href="docs/screenshots/parent-timetable.png"><img src="docs/screenshots/parent-timetable.png" width="440" alt="Preview of imported timetable"></a> |
| See upcoming days and activities. | Import school schedules and check them before saving. |

[Explore more screenshots](docs/GALLERY.md) · [See the complete feature list](docs/FEATURES.md)

## Made for family life

- **Daily routines:** repeatable checklists, personal tasks and shared chores.
- **School and activities:** timetables, homework, equipment, holidays and departure reminders.
- **Reusable packing lists:** catalogue equipment, define quantities and reusable templates, and prepare independent checklists for activities and transfers between homes. Recurring checklist policies and check history are included in the candidate source.
- **Family calendar:** chronological overview across children, child filtering, overlapping event indicators, equipment progress and explicit shared-trip planning.
- **Two households:** recurring custody schedules, exceptions, annual holiday proposals requiring parent confirmation, recorded custody history and routines adapted to each home.
- **Motivation:** optional focus tools, personal goals and rewards.
- **Your devices:** one responsive web interface for parents and children, on phones, tablets and computers; install it as a home-screen web app (PWA). Native Android, iOS and Windows clients use the same interface.
- **Your family's space:** keep family data on your own local server, with no compulsory cloud account, ads or GPS tracking. Connect through trusted HTTPS on your family network.
- **Your language:** 34 selectable interface languages, including four primary languages and 30 beta options.

The features above describe the current candidate source, not a fully validated release. Platform and integration checks are still in progress.

## Your family, your devices, your data

KidOnTrack is designed around a local server that manages the family's routines, accounts and calendar. Clients keep an authorized local copy of the planning and can synchronize when the server is available again. Daily actions and administration are separate: parents must be connected to the server to save administrative changes. No administrative drafts are stored or automatically sent.

### Offline use and synchronization

The candidate implements a rolling 30-day planning window, offline task and equipment checks, preparation and departure confirmations, personal tasks, reward requests and read-only parent consultation. Authorized daily actions can be synchronized automatically once the server is available. The server validates permissions, revisions and actual progress; conflicting actions require review. Supported same-day task undo and personal-task creation/completion are included in the candidate. Pending work is retained for review when authorization expires or a compatible server is unavailable; revoked profiles require reauthorization of the same account. Do not treat this as a guarantee against device or storage failure.

The web interface verifies cached resources, and native client source includes independently signed web-shell startup and recovery paths. Full cold-start offline operation, cache-loss recovery, dynamic Android HTTPS enrollment, widget expiration and reminder delivery still require device acceptance. Local focus tools, a timer and appearance settings do not need deferred account writes. Background synchronization while a device sleeps is not guaranteed.

### Privacy and backups

Use trusted HTTPS and keep the server on a private network; no public WAN port is required. Parents with full permissions can export a sanitized SQLite backup while authenticated online. Direct, disk-backed native export candidates exist for Android, iOS and Windows; Windows currently requires a local NTFS destination. Exported databases are sensitive and are not encrypted by the export mechanism. Native file handling, interruption recovery and actual restoration still need validation; use synthetic data for these tests. See [local HTTPS](docs/LOCAL-HTTPS.md) and [installation guides](docs/INSTALL.md).

Internet access is not intended to be required for everyday local use. Optional weather, external calendars and remote push notifications require their respective online services. Local reminders depend on device permissions and operating-system scheduling.

## Available languages

**Primary languages (4):** English (`en`), Français (`fr`), Nederlands (`nl`), Deutsch (`de`).

**Additional beta languages (30):** Română (`ro`), Slovenčina (`sk`), Slovenščina (`sl`), Svenska (`sv`), Eesti (`et`), Suomi (`fi`), Hrvatski (`hr`), Magyar (`hu`), Italiano (`it`), Latviešu (`lv`), Lietuvių (`lt`), Polski (`pl`), Português (`pt`), Malti (`mt`), Български (`bg`), Čeština (`cs`), Dansk (`da`), Ελληνικά (`el`), Español (`es`), Bosanski (`bs`), Català (`ca`), Lëtzebuergesch (`lb`), Македонски (`mk`), Українська (`uk`), Galego (`gl`), Norsk (`no`), Русский (`ru`), Shqip (`sq`), Српски (`sr`), Türkçe (`tr`).

The interface contains 34 selectable language packs. The 30 beta packs are partly reviewed, may display English where translations are missing or unreliable, and are not fully validated by native speakers. Automated structural checks cover the web interface, built-in catalog and native resources; they do not establish translation accuracy. The Windows native client and server include an EN/FR/NL/DE message catalogue with English fallback for other system languages, pending native acceptance.

[Language registry](kidontrack/static/locales/manifest.json) · [Localization status](docs/EUROPEAN-LOCALIZATION.md)

## Getting started

Independent Windows installer source recipes: [Windows guide](docs/INSTALL-WINDOWS.md). Compiled and signed installers remain pending.

Choose one local server for your family. The devices connect to it over your local network. No cloud hosting service is part of the supported installation scope.

| Server platform | Installation and status |
|---|---|
| Synology NAS | [Docker / Container Manager guide](docs/INSTALL-SYNOLOGY.md). Legacy hardware acceptance pending. |
| QNAP NAS | [Container Station guide](docs/INSTALL-QNAP.md). Device acceptance pending. |
| Linux / Docker | [AMD64 installation guide](docs/INSTALL-DOCKER.md). Final release kit pending validation. |
| Raspberry Pi 64-bit | [ARM64 guide](docs/INSTALL-PI.md). Physical Pi acceptance pending. |
| Windows | Lightweight tray server with first-parent setup. Development builds; guided TLS generation/replacement and opt-in LAN discovery in source; device trust, physical discovery tests and final installer pending. |

| Client | Access |
|---|---|
| Browser / PWA | Trusted HTTPS address; add to home screen in a compatible browser. |
| Android and iOS | Hybrid native clients, with the shared web interface, widgets and local reminders. Development builds; signed public distribution pending. |
| Windows laptop / PC | Independent WebView2 client for parents and children. Development builds; final installer pending. |

The installation guides describe the target setup. Do not treat development archives or unsigned builds as the final release. Installation packages will be listed on the [release page](https://github.com/Cheetah350/KidOnTrack/releases) after validation.

<p align="center"><img src="docs/branding/kidontrack-app-icon.jpg" width="100" alt="KidOnTrack mobile app icon"><br>KidOnTrack app icon</p>

In an isolated test installation, create synthetic child accounts and test invitations, synchronization and recovery on each device. Do not use real accounts or family information until the release is validated.

[Installation overview](docs/INSTALL.md) · [RC1 source](https://github.com/Cheetah350/KidOnTrack/tree/release/v0.9RC1) · [Native client information](mobile/README.md)

<sub>RC1 is a release candidate, not a stable version. Screenshots illustrate the interface with example data; some screens are in English. Public distribution awaits final acceptance.</sub>

## Validation before the first release

The release candidate is undergoing integration, native-platform and independent security review. A passing isolated test does not certify the full application. Release gates include the pinned application test suite, native builds, physical offline and backup/restore acceptance, legacy NAS resource measurements, language review, dependency/license checks and publication privacy checks.

For development testing, follow [the acceptance tracker](docs/RC1-PRIORITY-TRACKER.md) and [the development status](docs/DEVELOPMENT_STATUS.md). Do not include real child data, credentials, private network details or unsanitized logs in public bug reports.

## License

KidOnTrack is licensed under the [GNU Affero General Public License, version 3 (AGPL-3.0-only)](LICENSE). You may use, study, modify and redistribute the software under its terms. If users interact with a modified version over a network, the AGPL requires an offer of its Corresponding Source as specified in section 13. Third-party components retain their own licenses; see [third-party notices](THIRD-PARTY-NOTICES.md).

[Local HTTPS setup and certificate trust (development)](docs/LOCAL-HTTPS.md).
