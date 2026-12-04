# KidOnTrack v0.9RC1 — release notes

**Active development note (2026-12-04):** feature freeze; current candidate uses SQLite V21, 34 languages, and a first-public-release policy without prior-distributed-server rollback. The original private artifact and historical CI links below are not current validation; no artifact has been replaced. Current-version restore, development migrations, verified web-shell recovery and all native gates remain mandatory.

**Active RC1 update:** 34 languages (four baseline and 30 beta) remain in development; only eight quarantined packs are removed. The original published artifact described below is unchanged and still includes all 42 until a replacement is approved.

Date: 2026-12-02. Public-facing label: v0.9RC1. Runtime/API version and container image tag: 0.9.0-rc1. Android versionCode 901; iOS marketing version 0.9.0 / build 901 (Apple's numeric version format). SQLite schema V15, unchanged by release packaging.

This is the first integrated 0.9 release candidate. Functional baseline: 74e790bf7239567b5e10438c1cbc5f0c0cbb4528. Its [functional CI](https://github.com/Cheetah350/KidOnTrack/actions/runs/46848995669), [security scan](https://github.com/Cheetah350/KidOnTrack/actions/runs/46848995584), [iOS simulator](https://github.com/Cheetah350/KidOnTrack/actions/runs/46848995579) and [source evidence](https://github.com/Cheetah350/KidOnTrack/actions/runs/46848995644) are green: 199 Python tests, 86 locale/role checks, 202 route navigations, 37 section clicks, 341 explicit clicks, 31,752 effective localization entries checked, V5/V14 rollback, Docker AMD64 with 256 MiB limit, Android debug build and iOS simulator. Release naming and documentation have their own CI. Do not infer physical validation from these runs.

Main features: routines/tasks, family and household-specific agenda, recurring custody rules, holidays, school imports, equipment, reminders, paired devices, offline access, personal milestones, optional weather and selected-event calendar integrations. See the [README](../README.md) for overview and installation.

Known limitations: 38 language packs are beta (English fallback); native semantic review incomplete. Legacy NAS compatibility, actual device installation, push and external provider acceptance, production signing and public distribution compliance remain pending. Complex multi-child transport/itinerary and complete custody history are among the partial requirements. See [coverage matrix](FINAL-RC-COVERAGE.md) and [physical acceptance](PHYSICAL-ACCEPTANCE.md).

RC1 is a private candidate, not authorization for production deployment. This document records the original tagged RC1 artifact. Further candidate development remains on release/v0.9RC1 until the owner explicitly authorizes RC2; the original tag and artifacts are unchanged. No production host, real family data or network access was used. No public release or repository visibility change.

Project license: AGPL-3.0-only; the existing private artifact predates this license decision and must not be published as the final release. Rebuild and verify the corresponding source and third-party notices before public distribution.
