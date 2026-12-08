# Native clients

**Owner-approved release scope (2026-12-08):** RC1 native clients Android and Windows only. iPhone/iPad use the Safari-installed PWA described in [installation guide](../docs/INSTALL.md), pending acceptance. Native iOS implementation, tests, known failures, signing and WidgetKit requirements are preserved for RC2; the native workflow is manual on the RC1 branch. No native iOS distribution in RC1. This is not authorization to begin RC2.

The optional Android private trust build requires exact host, independently verified CA hash, external resource directory and explicitly selected Python interpreter. See ../docs/LOCAL-HTTPS.md. The ordinary build retains system trust; arbitrary runtime private-CA enrollment remains open.

iOS departure reminders also include a single bounded one-minute repeat, with a persistent unique notification plan and shortened-window cancellation. Foundation contracts passed; background OS delivery may still be late and actual UserNotifications integration is pending.

Android departure reminders can offer one local repeat after one minute when the departure and cached summary remain valid; no repeat after expiry, no server write, no guaranteed delivery time. Source-level integration and Java model contracts only; physical alarms, permission transitions and iOS native snooze remain pending.

Android and iOS now expose renderer recovery without a deliberate profile purge; iOS additionally distinguishes TLS/HTTP/transport failures in association and navigation. Explicit retry returns to the saved origin root, never the invitation. Existing platform trust remains in force. Native builds, actual renderer termination and full offline cold-start acceptance remain pending.

Daily native summaries now expire at the household civil-day boundary, capped by the offline window and 24 hours. An older shell without this metadata cannot populate a newer widget. OS delivery is best effort; SDK builds, actual notifications and full cold-start offline operation remain pending.

For development only, [LOCAL-HTTPS.md](../docs/LOCAL-HTTPS.md) describes the optional exact-local-host Android private CA resource overlay. Default builds use system trust only. No generic in-app enrollment or device validation is claimed.

The Android and iOS clients embed the KidOnTrack web interface. On first launch, enter the private server's HTTPS address or paste an invitation link. The server origin is stored on the device. Invitations are passed to the web interface for one-time redemption. The app accepts HTTPS connections with a certificate trusted by the operating system. Private network access such as Tailscale must already be configured on the device.

The home-screen widgets display task progress and the next departure time from the last successful child dashboard load. Widget data is eligible for display for 24 hours, with refresh timing managed by the operating system. Confirmed sign-out, session loss detected by the web interface, and device reset clear the snapshot and cancel native reminders. A revocation made while the device is offline takes effect in the native client after reconnection or snapshot expiry.

Local reminders are optional. Enable or disable them in the native controls. The app schedules a generic reminder around five minutes before the next departure in the snapshot. Android alarm delivery is inexact and can be delayed by power management. Enablement and reminder delivery depend on the platform's notification permissions. Native reminders are independent of Web Push. The native controls and reminder text have English, French, Dutch and German resources.

## Android

Use JDK 17, Gradle 8.9, Android SDK 35 and build-tools 35.0.0. From `mobile/android` run:

```bash
gradle :app:testDebugUnitTest :app:lintDebug :app:assembleDebug
```

The debug APK is written to `app/build/outputs/apk/debug/app-debug.apk`. With a test emulator or device connected, `adb install -r app/build/outputs/apk/debug/app-debug.apk` installs the debug build. Use a synthetic HTTPS server and synthetic child account for association, widget and notification checks. Forgetting the server clears browsing data on supported WebView versions. Older WebViews use Android's app-storage reset and may require the user to reopen the app.

Signed release builds require `KOT_KEYSTORE`, `KOT_STORE_PASSWORD`, `KOT_KEY_ALIAS` and `KOT_KEY_PASSWORD` in the signing environment, followed by `gradle :app:assembleRelease`. The app uses the AndroidX WebKit origin-scoped message bridge. Actual device association, Android permission prompts, widget expiry timing and reminders across reboot remain physical-device checks.

## iOS

Use macOS, Xcode and XcodeGen. From `mobile/ios` run `xcodegen generate` and open `KidOnTrack.xcodeproj` to build the app and embedded WidgetKit extension. For device signing, select an Apple developer team, set unique bundle IDs in `project.yml` and configure the same App Group in both target entitlements and `Shared/Snapshot.swift`. Test the HTTPS association, widget refresh, notification permission, and forget-server flow with synthetic data. Swift syntax, localizations and project metadata can also be checked on Linux.

The hosted iOS simulator workflow checks native Swift contracts, builds the unsigned app and extension, validates their bundle metadata, installs and launches the app, and captures the setup screen. Passing it is not evidence of physical-device delivery, App Group signing or real notifications.

## Initial server verification (RC1 development)

Before first association, the updated native clients check the selected server's `/api/health` endpoint using ordinary platform HTTPS validation, without forwarding the invitation fragment or following redirects. A successful response must identify KidOnTrack. This marker is not a certificate or proof of ownership. The operator must select the correct private address and independently establish trust. The address is saved only after this check. First association requires a reachable updated server; existing associations do not run the preflight on cold start. On iOS allow local network access when appropriate. Android does not automatically trust a user-installed private CA; do not broaden trust globally or bypass WebView certificate errors. See [local HTTPS guide](../docs/LOCAL-HTTPS.md) for platform limitations. No native build or physical acceptance claimed.

## Optional local server discovery

The unassociated setup screens include a temporary local server search using Android NSD or iOS Bonjour. Select an unverified hint, then explicitly connect using the existing HTTPS preflight. A Windows server can opt in to a two-minute advertisement. Existing associations never auto-switch. Direct address and invitation entry remain available. No actual multicast or native build acceptance yet; see [local HTTPS guide](../docs/LOCAL-HTTPS.md).
