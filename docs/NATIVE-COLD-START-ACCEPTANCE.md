# Native cold-start acceptance — RC1 (not yet passed)

**Actual release-tree preflight (2026-12-04).** The pinned Git tree and static inventory contain 116 declared resources (2,427,424 bytes in the tree), all present. The OAuth return document referenced the obsolete `090dev` stylesheet, which the current service worker's exact-path policy refuses; use the root document's current stylesheet version. Added pytest checks for exact main-document assets, callback stylesheet parity, PWA icons, catalogue, all 34 active locale files and selectable SVG icons, and real release-tree sign/export parity with the server manifest. The existing manual Android package contract now also exports the complete candidate using an ephemeral test key, installs/selects/reopens it and rechecks every asset and worker in the JVM store. New Java contract compiled and passed locally against a two-asset synthetic signed package with BC 1.80; full actual tree and BC 1.87 execution require the complete checkout/manual CI. Python new test syntax compiled only. OAuth and separately vendored OCR resources remain outside the signed offline inventory; no claim that arbitrary online code is independently authenticated. No production key, client loader or TLS change, CI dispatch or publication. Native runtime acceptance remains open.

**P1.3/P1.5/P1.7 signing and storage audit (2026-12-04).** The signing CLI previously accepted seven tested URL forms that the native exporter rejects. The signer/exporter now share the existing strict native ASCII grammar, including maximum 1024 characters, canonical root and manifest, and nonempty single query. No format, identity or key change for existing valid inventories. A previously loaded Android generation could follow a redirected store root with intact signed bytes; root canonicality is now rechecked before staging, marker reads, recovery, selection and returned-byte reads. iOS rechecks its canonical root before serving previously loaded assets/worker as well as store operations. Actual local validation: 13 Python pytest cases passed (7 failed against the exact old signer; real ephemeral Ed25519 export); complete Java store contract against two Python-exported synthetic signed packages passed with OpenJDK 21, `javac --release 17`, BC 1.80; before fix the new root test reproduced an accepted redirected asset. All existing store assertions retained. Gradle BC 1.87 not available locally. Swift syntax parsed, CryptoKit/store test not executed. Exact tested code/test blobs: signer `0d715dae981fe03906257b96aa31d106e105836a`, exporter `ee5bffc612e061b6a1b7096b4d3428a3224d6e07`, pytest `24a0b1765a8c60dcb01df9fc698fc38a9b4f0b34`, Android store `bdf06d89030968668606e508a5c886c02189d0f9`, verifier `62b5a581d76d83e8ced988e7b3f6370559519b7e`, Java contract `e447c7adff3a4c1bfc31671599fe953dbf659621`. App-private exclusive filesystem assumption unchanged; this is not protection against concurrent malicious writers. No production trust pin, native loader activation, transport/queue migration, CI or deployment. All corresponding acceptance gates remain open.

**V21 review:** native activation remains open; no production runtime modification in this campaign. The current Android WebView, Windows WebView2 and iOS WKWebView still navigate to the family HTTPS origin. Independent local-shell activation needs trusted pin provisioning, reviewed origin-bound session and queue migration, narrowly authenticated API transport and actual native SDK/device tests. Do not equate store discovery with activation.

**V20 recovery discovery (2026-12-03):** Android, Windows and iOS stores can discover the exact independently pinned bundle among at most 64 entries/four candidates, verify it without trusting the marker and return a generation identifier. No activation, marker change, TLS trust change, deletion or automatic rollback. Java/Windows regression source added, not executed. SDK builds and all physical acceptance gates remain open.

**Continuation (2026-12-03):** explicit pinned-generation read in all three stores; strict Android marker/UUID/symlink handling, iOS directory rechecks and bounded Android CA enrollment record with independent origin/fingerprint validation. New JVM/Windows regression source not executed. No automatic selection, WebView activation, production pin provisioning or runtime TLS change. All native acceptance gates remain.

**Pre-release CI preparation (2026-12-03):** the owner excludes previous distributed server-release rollback only. Independently verified web-shell recovery, controlled local generation selection and queue retention remain mandatory. Manual CI now includes persistent Chromium shell lifecycle, exact Gradle BouncyCastle 1.87 Java package/TLS contracts, Swift CryptoKit/grammar contracts and Windows signed-store console contracts. No CI or native activation executed; device/transport/signing gates remain open.

## Windows verified generation store candidate — 2026-12-03

`windows/Verification/VerifiedShellStore.cs` ports the independent signed package format with bounded reads, exact inventory, redirected-path rejection, explicit staging/selection, re-verification and retained generations. Private ACL-protected local root and independently authenticated key/release pins are caller obligations. No link to the client, no WebView2 origin/transport/session change and no claim of OS or power-loss durability. Run `dotnet run --project tests/WindowsShellVerifier/WindowsShellVerifier.csproj` and `dotnet run --project tests/WindowsShellVerifier/WindowsShellVerifier.csproj -- --reparse` on an authorized .NET 10 Windows test host; the latter requires symlink privileges. Two synthetic public-only signature vectors were independently verified in Python; C# compile/runtime tests were not run here. All physical acceptance rows remain pending.

## Android Ed25519 compatibility checkpoint

Lightweight Ed25519 verification is wired into the existing Android shell verifier without changing TLS or activating a local WebView shell. 18 verifier + 19 store JVM contracts passed with BC 1.80 on OpenJDK; Gradle pins 1.87, which was not restored or built here. API 26–32 and 33+ acceptance, production pin distribution and activation remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).


## Updated worker suites

Both complete Node shell suites passed on exact commit 42d6c8f blobs (see [audit](AUDIT-RC1.md)); browser and native acceptance remain open.

## Cache reuse follow-up

Shared worker rejects malformed protocol-1 fields and can reuse a fully verified exact generation offline. Isolated Node contracts passed; no physical cold-start row closed. Chromium policy still blocks the loopback preflight. Native trust and loader gates unchanged.

## Targeted continuation

Swift package grammar passes 20 Foundation contracts; iOS verified store is a candidate with compile-only API stub typecheck on Linux, not Apple validation. Existing Android/Windows candidates remain unchanged. Shared service-worker selection marker/HTTP checks hardened; 21 exact-fragment Node assertions passed. No physical acceptance row is closed. See [AUDIT-RC1.md](AUDIT-RC1.md).

## Additional development evidence — 2026-12-03

Python verified package export and Java generation store pass 19 synthetic cross-language contracts. They remain disconnected from the actual Android app; iOS and Windows store ports and local-shell transport are outstanding. Full Node service-worker contracts pass using real WebCrypto/streams with storage/network doubles. `tests/browser_shell_lifecycle.py` attempts persistent-profile reopen, loss/corruption/recovery and queue/localStorage retention; Chromium was launched but initial loopback navigation was blocked by ERR_BLOCKED_BY_ADMINISTRATOR. No browser assertion or physical acceptance was completed. Do not bypass that policy. Run on an authorized lab host. All physical rows remain pending.

The same-origin service worker provides integrity and recovery but is not an independently trusted native bootloader. Android/Windows WebViews may reuse persistent browser storage; WKWebView with arbitrary family domains has a separate service-worker restriction. Do not equate browser reload, fresh document, renderer recovery, process restart, and physical reboot.

## Current development components

- Android: `NativePrivateCa` verifies one independently pinned DER CA, validity, CA permissions and self-signature for an exact local DNS origin. It constructs a private SSLContext and fixed health-probe connection. Standard hostname checking, no redirects and no global trust changes. It is not called by MainActivity and does not alter WebView TLS. Isolated Java test uses only generated certificates and loopback TLS. Reproduce from a trusted checkout: `python tests/native_private_ca_contract.py` (JDK 17+ and cryptography installed).
- iOS: `App/ShellVerifier.swift` uses CryptoKit Ed25519 and SHA-256. It accepts typed metadata and a bounded immutable staged source, not a network URL or arbitrary JSON. Linux Swift syntax parsed, CryptoKit execution and Xcode remain pending. On a trusted macOS host: `swiftc mobile/ios/App/ShellVerifier.swift tests/ios_shell_contracts.swift -o /tmp/kot-ios-shell-contracts && /tmp/kot-ios-shell-contracts`.
- Windows: standalone `windows/Verification` candidate uses BouncyCastle.Cryptography 2.7.0 (official NuGet; not linked by the production client). Reproduce on a trusted .NET 10 SDK host: `dotnet run --project tests/WindowsShellVerifier/WindowsShellVerifier.csproj`. Dependency restore, audit, compilation, tests and packaging not executed. WebView2 client source now ignores stale/cancelled navigation completions, recognizes HTTP failures and TLS errors and requires an explicit retry after a TLS failure. Native build unrun.
- Common: `tests/browser_release.py` now closes the offline child's only page and opens a fresh document in the same context, checking the same pending queue identifier and visible completion before reconnecting. This is an added regression, not an executed browser or OS cold-start test.

## Physical acceptance matrix (each row must run separately on Android, iOS and Windows)

Use disposable synthetic family server/children, valid HTTPS and a verified signed release. Record commit, OS/runtime, build/installer fingerprint and result. Do not capture credentials, private URLs or real family data.

| Test | Required outcome |
|---|---|
| Associate on trusted LAN; seed 30 days | Authenticated account-specific snapshot and complete verified shell; no other household data |
| Disable network *before* opening app; force-stop/terminate then reopen | Daily child UI works from persistent verified bytes, no initial Internet request needed; queue remains available |
| Cold launch after OS/device reboot | Same authorized planning and queue; no dependence on volatile renderer memory |
| Child action offline, force-stop/reopen, reconnect | Same operation ID; one idempotent application or explicit conflict, no silent loss |
| Parent launch offline | Read-only consultation, no administrative draft, request or replay |
| Expired window, revoked account, altered clock | No new unauthorized action, pending work remains visible; revocation reconciled online |
| Remove activation marker, preserve cache | Restore only exact verified selected shell on safe fresh navigation |
| Remove all shell bytes, no network | Explicit failure/recovery, no clearing account or queue; repair only after trusted exact bytes available |
| Corrupt asset/manifest, wrong signature/key/identity | Reject before activation/execution; keep valid authorized previous bundle and queue |
| Update with open form, old renderer or incompatible queue contract | No forced replacement; no automatic replay of incompatible payload, safe explicit recovery |
| Wrong CA/name, expired leaf, redirected origin | TLS fails closed; no automatic acceptance, broad root installation, or certificate bypass |
| Private CA replacement and account/server change | Independent authorized fingerprint; explicit revocation/change and isolated account storage |
| Native reminder/widget after reboot/expiry | No stale sensitive payload or claim of guaranteed OS delivery |

Android must cover API 26–32 and API 33+, Windows its supported WebView2/runtime and installers, iOS the minimum iOS 16.4 and supported current version. Include clean install and migration from earlier RC1 builds. All rows PENDING physical acceptance.

## Architecture gates

Do not move family cookies or signed child grants to a new origin without a reviewed migration. A verified native local shell requires independently distributed pins, strict bounded manifest/signature parsing, immutable staging, atomic selection, narrow authenticated same-origin-equivalent API transport, exact TLS/host verification, CSRF/session isolation, and compatible rollback/queue semantics. Never fetch the sole trust root from the candidate server. Never add native private entitlements or ignore WebView SSL failures.

Sources: [Apple CryptoKit](https://developer.apple.com/documentation/cryptokit/curve25519/signing/publickey), [WebKit app-bound domains](https://webkit.org/blog/10882/app-bound-domains/), [Android Signature](https://developer.android.com/reference/java/security/Signature), [Microsoft WebView2 navigation completion](https://learn.microsoft.com/en-us/dotnet/api/microsoft.web.webview2.core.corewebview2navigationcompletedeventargs), [Bouncy Castle NuGet](https://www.nuget.org/packages/BouncyCastle.Cryptography/2.7.0). No production trust or dependency update was activated.
