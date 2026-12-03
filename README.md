<p align="center"><img src="docs/branding/kidontrack-logo.jpg" width="520" alt="KidOnTrack — Plan. Prepare. Remember."></p>
<p align="center">More independence for children. A little less to remember for parents.</p>
<p align="center"><b>English</b> · <a href="README.fr.md">Français</a></p>

<p align="center"><a href="#a-day-with-kidontrack">Discover the app</a> · <a href="#for-parents">For parents</a> · <a href="#getting-started">Get started</a></p>

**KidOnTrack v0.9RC1 — first release candidate** · Local-first family organizer

> Release candidate in preparation. Final installation packages and platform acceptance are pending. Use synthetic data for testing until the release is validated.

Development status: bounded family calendar in the family timezone with effective start-of-event household filtering, reusable packing templates, a structured equipment catalogue and quantity-based models and explicit future one-off activity and household transfer checklists with read-only action history (online checks only), and structured custody rules with preview/confirmation workflows. Signed shell export and staging are preparatory only. See [RC1 priorities and acceptance](docs/RC1-PRIORITY-TRACKER.md).

Language support: 34 selectable languages (4 baseline, 30 beta). Everyday beta labels have received an additional editorial pass; sensitive unreviewed text falls back to English. Full linguistic and device validation is pending.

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
- **Reusable packing lists:** prepare equipment templates and copy them into an activity before saving; existing checklists remain independent (release-candidate validation pending).
- **Family calendar:** chronological overview across children, child filtering and overlapping event indicators; equipment progress (development source, integrated validation pending).
- **Two households:** schedules and routines that can follow custody arrangements.
- **Motivation:** optional focus tools, personal goals and rewards.
- **Your devices:** one responsive web interface for parents and children, on phones, tablets and computers; install it as a home-screen web app (PWA). Native Android, iOS and Windows clients use the same interface.
- **Your family's space:** keep family data on your own local server, with no compulsory cloud account, ads or GPS tracking. Connect through trusted HTTPS on your family network.
- **Your language:** 34 selectable interface languages, including four primary languages and 30 beta options.

## Your family, your devices, your data

KidOnTrack is designed around a local server that manages the family's routines, accounts and calendar. Clients keep an authorized local copy of the planning and can synchronize when the server is available again. Daily actions and administration are separate: parents must be connected to the server to save administrative changes. No administrative drafts are stored or automatically sent.

The 30-day rolling offline mode, deferred task and equipment checks, preparation and departure confirmations, personal-task creation, reward requests, read-only parent consultation and automatic synchronization are implemented in the development source and await integrated acceptance. Deferred actions are checked against server permissions and revisions; conflicts require review. The development source also supports undo of a child's own current-day completed individual, shared or rotating tasks when authorized by a refreshed planning snapshot, including applicable custody and checklist tasks. A new personal task can be checked before its first synchronization, with atomic server creation/completion if it is still the current day; integrated acceptance is pending. The offline planning also projects one-per-custody-period tasks and provisional personal milestones; reward requests are validated against actual server progress after synchronization. Rejected changes can be reviewed and discarded individually; expired planning does not silently hide pending work. A compatible server is required for deferred synchronization; pending changes are retained if the server does not support the current replay contract. Offline focus, an on-screen timer and device-local appearance settings work without deferred account changes; server reminder snooze requires connectivity. The optional Android private-build trust setup is documented in [Local HTTPS](docs/LOCAL-HTTPS.md); generic private CA enrollment is not yet validated. Optional temporary LAN discovery for compatible hosts is described in the local HTTPS guide; manual connection remains available. Native widget summaries have a household-day expiration; device notification delivery and full native offline startup still require physical validation. The server must be reachable to refresh the planning; an expired offline authorization requires reconnection. Remote synchronization is not guaranteed while a device is asleep. Native cold-start offline operation and local HTTPS onboarding are still being validated and developed. Native clients have source-level recovery paths for rendering failures without deliberately erasing local state; device acceptance is pending. Android and iOS local departure reminders include a bounded one-minute repeat in the development sources; physical delivery remains unvalidated. The verified web shell checks cached resources and repairs only matching versioned bytes; full offline startup on target devices remains pending. Private Android build resources are checked against the exact host and expected public CA fingerprint before compilation; the standard app retains platform trust.

Internet access is not intended to be required for everyday local use. Optional weather, external calendars and remote push notifications require their respective online services. Local reminders depend on device permissions and operating-system scheduling.

## Available languages

**Primary languages (4):** English (`en`), Français (`fr`), Nederlands (`nl`), Deutsch (`de`).

**Additional beta languages (30):** Română (`ro`), Slovenčina (`sk`), Slovenščina (`sl`), Svenska (`sv`), Eesti (`et`), Suomi (`fi`), Hrvatski (`hr`), Magyar (`hu`), Italiano (`it`), Latviešu (`lv`), Lietuvių (`lt`), Polski (`pl`), Português (`pt`), Malti (`mt`), Български (`bg`), Čeština (`cs`), Dansk (`da`), Ελληνικά (`el`), Español (`es`), Bosanski (`bs`), Català (`ca`), Lëtzebuergesch (`lb`), Македонски (`mk`), Українська (`uk`), Galego (`gl`), Norsk (`no`), Русский (`ru`), Shqip (`sq`), Српски (`sr`), Türkçe (`tr`).

The interface contains 34 selectable language packs. The 30 beta packs are partly reviewed, may display English where translations are missing or unreliable, and are not fully validated by native speakers. Automated structural checks cover the web interface, built-in catalog and mobile resources; they do not establish translation accuracy.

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

Once installed, create the children's accounts, send an invitation from the parent screen, and open KidOnTrack on each device. The family can then use it like a regular app.

[Installation overview](docs/INSTALL.md) · [RC1 source](https://github.com/Cheetah350/KidOnTrack/tree/release/v0.9RC1) · [Native client information](mobile/README.md)

<sub>RC1 is a release candidate, not a stable version. Screenshots illustrate the interface with example data; some screens are in English. Public distribution awaits final acceptance.</sub>

## License

KidOnTrack is licensed under the [GNU Affero General Public License, version 3 (AGPL-3.0-only)](LICENSE). You may use, study, modify and redistribute the software under its terms. If users interact with a modified version over a network, the AGPL requires an offer of its Corresponding Source as specified in section 13. Third-party components retain their own licenses; see [third-party notices](THIRD-PARTY-NOTICES.md).

[Local HTTPS setup and certificate trust (development)](docs/LOCAL-HTTPS.md).
