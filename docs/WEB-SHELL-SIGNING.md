# Independent web-shell signature (RC1 development)

**G04 — Android notice verification (2026-12-09).** Debug and Release build-time staging requires Python 3.11+ (`-PkotReleasePython=/absolute/path/to/python`, project Python 3.13 recommended). The tracked `licenses/android/runtime-policy.json` binds each expected component/version to exact archive SHA-256 and license bytes; any change requires review. After assembling and signing the actual APK, from the trusted exact checkout run `python scripts/check-android-notices.py /path/to/signed.apk --expected-inventory mobile/android/app/build/generated/kot-notice-assets/kot-notices/runtime-inventory.json --output android-notices.json`. Retain the report, separate resolved inventory, artifact hash and signature verification. This checks exact packaged notice coverage/bytes, not legal sufficiency or production signing authorization. See [final audit resolution](ASTRA-AUDIT-RC1-FINAL-GATE-RESOLUTION.md).

**P1.7 Release OCR preflight (2026-12-05).** Previously all three native Release recipes could accept an independently signed empty OCR index. Release now requires a nonempty complete canonical OCR inventory, exact staged core/worker/pack bytes and repository dependency lock, independent Ed25519 verification and no redirected or unexpected files in those trees. Android checks before Release build; iOS additionally checks the built resource tree, Windows checks the publish tree. Debug-only fixtures retain their empty-index path; Windows manual Release-configuration fixture now prepares actual locked OCR in a temporary copy. Python 3.13 local pytest: 19 passed with actual ephemeral Ed25519 signatures and filesystem fixtures (18 rejection cases). Exact verifier/test blobs `b87567ad509c75716f95e19333b3c9c9f5f1fcca` / `f4daca99e194389f638bce19058c73bbf87ccd15`; all four unchanged signer/export/manifest/prepare dependency blobs matched HEAD. No actual npm restore, SDK build, APK contents check, production keys, OCR runtime or CI executed. Build-time staging is operator-controlled; runtime verification remains mandatory. This is a gate, not evidence that the actual vendor pack meets the existing limits.

**Post-Astra checkpoint (2026-12-05).** Five independent findings (A1/A3/A4 P1; A2/A5 P2) have correction candidates in four commits through `cdcd13c80b0d0ddff750eafa8ad78e2e6228318d`. 160 targeted local assertions pass (112 added); real npm vendoring, native SDK/physical acceptance and remaining RC1 gates still open. See [independent audit](ASTRA-AUDIT-RC1.md) and [resolution/evidence](ASTRA-AUDIT-RC1-RESOLUTION.md). No CI or release authorized.

**P1.7 optional native OCR signature coverage (2026-12-05).** The signed core inventory now contains the small `ocr-index.kot`; the native distribution stages a separate `kot-ocr` sibling. Native clients verify the exact requested file against the index read from the independently pinned core, before returning any bytes. No network fallback, no query aliases, no OCR load at cold start. Limits: 64 files, 8 MiB per file, 96 MiB aggregate, 64 KiB index. Preparation checks required resources/licenses and the exact repository npm dependency lock; empty index is for development fixtures only, not OCR acceptance. Local tests on exact candidate blobs: Python 10 passed (including real ephemeral Ed25519 index binding and tamper rejection); Java 17 passed with real SHA-256; Swift Foundation 17 passed with synthetic digest adapter, not Apple CryptoKit. C# contracts and all three native integration call sites are unexecuted. Actual vendor package preparation, dependency/model/WASM license review, WebView worker/PDF/OCR execution and production signing remain release gates. No CI dispatched.

### Preparing the OCR-enabled native release

Use an isolated release checkout and a new operator-controlled staging directory outside the static tree. Run the existing `scripts/vendor-ocr.sh` (with the locked npm dependencies), then:

```sh
python -m scripts.prepare_ocr_pack --static-root kidontrack/static --output /trusted/staged-assets/kot-ocr
```

Release builds now require Python 3.13 with the repository's pinned cryptography dependency installed in the trusted build environment. The verifier is `python scripts/check_native_release.py --assets /trusted/staged-assets --key <raw-public-key-hex> --pin <key-sha256> --bundle <bundle-id>` (public inputs only). Android selects its interpreter with `-PkotReleasePython=/absolute/path/to/python`, iOS with `KOT_RELEASE_PYTHON`, Windows with `-p:KotReleasePython=...` (default `python`). Regenerate the iOS Xcode project after staging both directories. A missing/invalid pack is a build error, not permission to increase resource limits or omit OCR. Android APK resource inventory must still be checked in acceptance.

Generate the independent core signature and export `kot-shell` **after** preparing this index; rebuilding the index changes the signed core identity. Supply the verified sibling directories to the Android assets root and Windows publish input; copy both into the iOS project resource locations before XcodeGen. Do not publish the empty-index development fixture as an OCR-enabled release. Verify actual packaged resources, upstream notices and the complete dependency/license inventory, and exercise OCR/PDF workers on each target platform. The server/PWA vendor path retains its existing HTTPS behavior; independent native signature coverage does not claim independent trust for a server-controlled PWA.

**P1.1/P1.7 native physical-path parity (2026-12-05).** The native verifiers previously checked distinct literal URLs but not the signer's distinct mapped static-tree paths. Reject root/index alias, two versions of one script and manifest/static-manifest alias, even with valid independent signature and correct bytes. iOS parser and CryptoKit verifier share the path mapping; manual workflow compiles that dependency. No change to canonical hash, valid package format, pins, 8 MiB cap or TLS. Actual OpenJDK `javac --release 17` + BC 1.80: original 18 contracts passed; old verifier accepted all three new independently signed public-only vectors; corrected exact verifier/test passed 21. Actual Swift Linux Foundation: original 20 package contracts passed; old parser accepted all three new mapped aliases; corrected exact parser/test passed 23. Tested Git blobs Java `f1f3995d29c2b8581ee28f4d882967a0b619c47f` / `d0124e869412d7f00c31a0c1867508d63ee2192e`, Swift grammar `d0f346c8343a55e7f7c5d7de00a18f36fed28313` / `d268628fafb4d8365deb34b2703cc8ef3b5cc267`. iOS CryptoKit and Windows verifier changes plus matching public-only vectors are static-review candidates; Apple SDK, .NET and Gradle-pinned BC 1.87 not executed. This is grammar parity, not a demonstrated key bypass; signed OCR distribution remains open and no resource limit is raised. No CI or deployment.

**P1.1/P1.7 shared shell manifest audit (2026-12-05).** Server previously accepted 19 test cases rejected by the signing/native contract or malformed inventory handling, including root query, noncanonical asset queries, duplicate physical paths, missing root, invalid inventory type, CRLF/oversize worker and redirected files. Move manifest construction to one bounded pure-Python implementation used by server and signer/exporter; keep direct signing CLI and module invocation, Ed25519 format, canonical hash and 8 MiB asset/worker limits. Service worker manifest validation now matches this grammar and refuses duplicate mapped paths; request interception stays separate to avoid wrong-version requests falling through. Actual local pytest 41 passed (28 new cases + 13 existing signature/export cases; old implementation failed 19 of the 28 new cases). Real ephemeral Ed25519 and filesystem fixtures, not a full API checkout. Node 22.16.0: 24 manifest grammar cases passed (old worker fails), full existing shell lifecycle and bounds suites passed against the corrected exact worker; synthetic CacheStorage/network, real Response/WebCrypto. Exact blobs server `2354d36aa20888470c66b5abae395cc93a0f6fab`, signer `963fb0378827f8c1da02efa5cf35fc79387ffb66`, worker `0b40eb7264a9b235cd8431c391921e3b9b362d93`, pytest `fb793e667d553158ee88a63a9af38a4a141e35d5`, JS `115306a240155cba34b9fe09d558557fb2a20d33`; unchanged lifecycle `a7806a7b95eb4dd7f5180f223a083137a5a50a03`, bounds `b8f140721b284923d78d02ae61aab9c5e1b68520`. No actual candidate full-tree export, browser/native/production signing or CI acceptance. This does not resolve optional signed OCR distribution or native migration/transport gates.

**iOS signed runtime integration candidate (2026-12-04).** The existing RootView/SecureWeb startup now loads the independently pinned bundled generation and registers a public WKURLSchemeHandler for `kot-shell` (stable per-family host derived from the exact HTTPS origin). No HTTPS interception or private entitlement. Native scoped fetch uses the public WKScriptMessageHandlerWithReply API, only main-frame signed documents, explicit `/api/` paths, bounded JSON requests/responses, no redirects and default URLSession TLS. Same server cookies/CSRF/authorization; the host-only HttpOnly/Secure/Strict cookie is validated and persisted in a device-only Keychain record bound to profile UUID and exact server origin, not returned to JS. Session epochs guard late responses. No administrative writes are persisted or replayed by the bridge. Shared UI uses the adapter only for signed iOS, checks actual localStorage/IndexedDB access before API use, and preserves cryptographically random UUIDv4 operations when randomUUID is unavailable. Existing legacy profiles are refused without erasure, not silently migrated across origins. Release build requires independent pins and bundled public package; manual CI includes an ephemeral-key signed simulator compile/package check. **Actual local tests:** Swift 6.2.1 Linux Foundation origin/API/cookie contracts passed on exact blobs policy `5b7f8c44ddaa251a001dc4f20c5ce956c1469c77`, test `f15010e04a8c9d64e9dc37f879a20dd9238d5a2d`, PrivateOrigin `09aa345fddea7ea65b1840577938e544ca601370` (before adding enum cases), metadata `0504866480509a84e738ff13df5c226e64132b5f`; runtime blob `a51589f48ed9ee96b253244d30f3aca1acee34e3` syntax parsed only. Node 22 adapter contract passed on exact `98a192054d8d7235ed5d2cae29b433d9c9282bdc`/`fbefaefd83ec79c5c65c416cc5938023cde04927` with synthetic bridge and unavailable storage, not real WebKit. **Open gates:** Apple SDK build, actual custom-scheme IndexedDB durability across restart, Keychain/session/cookie lifecycle, server integration, offline queue replay, storage capability in iOS 16.4+, migration, dynamic CA Android, release pins. Signed iOS optional OCR vendor files are denied rather than executing unsigned server code; OAuth external navigation and Web Push are not validated, so no release acceptance or scope reduction. Backup bridge response is bounded at 16 MiB; larger backups require separately tested streaming path. Abort rejects JS result, not a guarantee of cancelling already dispatched mutations. No CI, deployment or new feature.

**Windows native runtime integration candidate (2026-12-04).** The Windows client now references the existing Verification project, uses independently compiled release pins to bootstrap the exact bundled signed package, and attaches WebView2 WebResourceRequested for all source kinds before the first navigation. Exact signed root/static/OAuth callback resources are served from verified bytes with CSP/MIME/no-store; missing resources fail closed; actual API requests remain browser-owned HTTPS with the existing cookies/CSRF. Legacy profiles and downgrade to legacy network-only mode are refused without erasure. New signed profiles suppress PWA service worker registration; optional online OCR remains outside independently signed core as in Android. Release publish requires trusted package/pins and includes the package directory; existing manual Windows CI now builds an ephemeral-key development fixture, not a production distribution. Added C# route parity, profile isolation, startup, marker recovery, packaged repair and unrelated queue-sentinel regression source to the existing console suite. No .NET SDK or WebView2 available locally; these C# tests, build, actual renderer/queue behavior, dependency restore/audit and physical acceptance are UNEXECUTED. No production key, profile migration, TLS change, CI dispatch or deployment. iOS remains separate: public WKURLSchemeHandler cannot intercept HTTPS.

**Android native runtime integration candidate (2026-12-04).** Signed-mode `MainActivity.open` now opens the real independently authorized bundled shell through the existing verified store, before creating/loading the WebView; exact asset reads are routed under the previously configured HTTPS origin. Real API requests retain browser TLS, secure cookies, CSRF and same-origin semantics; no native cookie/token export, arbitrary HTTP bridge or certificate exception. New signed profiles suppress PWA worker registration and reject worker requests; root/static requests never fall back to server bytes on missing/invalid assets. OAuth callback and license assets now included in signed inventory, optional online OCR vendor files still use ordinary TLS and are outside independent signature scope (not protection from an adversarial OCR server). Existing legacy profiles are deliberately refused rather than silently migrating/erasing queues or allowing an old controlling worker; an explicit reviewed migration remains open. Signed debug requires independently supplied build pins and assets; release pre-build rejects missing inputs. Manual GitHub CI adds an ephemeral-key debug fixture build and JVM actual-tree startup/marker recovery, not a production key or release. Local OpenJDK `javac --release 17`: 33 route and 11 bounded package-copy contracts passed on exact blobs (route `0d3f2d55c7286c9eda3c524c8ab219bed2356fbd`, route test `218b53229090e36bbeebdde20209671a79d92ade`, copy `a3cbeb97f056f015a31005d0fbb4665c5c98edaa`, copy test `37b241774b9ceb566be5af4331b13af1d2d8c14f`, PrivateOrigin `14bb90dff6ae57448c08d962a5b9d6c9624c1a28`). No Android SDK build, WebView execution, actual-tree bootstrap test, migration, production pins or dynamic CA enrollment validated. Native WebView feature/provider support and physical/offline/account/replay acceptance remain open. No Windows/iOS runtime activation in this tranche; iOS public scheme handler cannot intercept HTTPS. No CI or deployment.

**Actual release-tree preflight (2026-12-04).** The pinned Git tree and static inventory contain 116 declared resources (2,427,424 bytes in the tree), all present. The OAuth return document referenced the obsolete `090dev` stylesheet, which the current service worker's exact-path policy refuses; use the root document's current stylesheet version. Added pytest checks for exact main-document assets, callback stylesheet parity, PWA icons, catalogue, all 34 active locale files and selectable SVG icons, and real release-tree sign/export parity with the server manifest. The existing manual Android package contract now also exports the complete candidate using an ephemeral test key, installs/selects/reopens it and rechecks every asset and worker in the JVM store. New Java contract compiled and passed locally against a two-asset synthetic signed package with BC 1.80; full actual tree and BC 1.87 execution require the complete checkout/manual CI. Python new test syntax compiled only. OAuth and separately vendored OCR resources remain outside the signed offline inventory; no claim that arbitrary online code is independently authenticated. No production key, client loader or TLS change, CI dispatch or publication. Native runtime acceptance remains open.

**P1.3/P1.5/P1.7 signing and storage audit (2026-12-04).** The signing CLI previously accepted seven tested URL forms that the native exporter rejects. The signer/exporter now share the existing strict native ASCII grammar, including maximum 1024 characters, canonical root and manifest, and nonempty single query. No format, identity or key change for existing valid inventories. A previously loaded Android generation could follow a redirected store root with intact signed bytes; root canonicality is now rechecked before staging, marker reads, recovery, selection and returned-byte reads. iOS rechecks its canonical root before serving previously loaded assets/worker as well as store operations. Actual local validation: 13 Python pytest cases passed (7 failed against the exact old signer; real ephemeral Ed25519 export); complete Java store contract against two Python-exported synthetic signed packages passed with OpenJDK 21, `javac --release 17`, BC 1.80; before fix the new root test reproduced an accepted redirected asset. All existing store assertions retained. Gradle BC 1.87 not available locally. Swift syntax parsed, CryptoKit/store test not executed. Exact tested code/test blobs: signer `0d715dae981fe03906257b96aa31d106e105836a`, exporter `ee5bffc612e061b6a1b7096b4d3428a3224d6e07`, pytest `24a0b1765a8c60dcb01df9fc698fc38a9b4f0b34`, Android store `bdf06d89030968668606e508a5c886c02189d0f9`, verifier `62b5a581d76d83e8ced988e7b3f6370559519b7e`, Java contract `e447c7adff3a4c1bfc31671599fe953dbf659621`. App-private exclusive filesystem assumption unchanged; this is not protection against concurrent malicious writers. No production trust pin, native loader activation, transport/queue migration, CI or deployment. All corresponding acceptance gates remain open.

**Pre-release CI preparation (2026-12-03):** the owner excludes previous distributed server-release rollback only. Independently verified web-shell recovery, controlled local generation selection and queue retention remain mandatory. Manual CI now includes persistent Chromium shell lifecycle, exact Gradle BouncyCastle 1.87 Java package/TLS contracts, Swift CryptoKit/grammar contracts and Windows signed-store console contracts. No CI or native activation executed; device/transport/signing gates remain open.

## Windows generation store candidate

The Windows port now provides a separate `VerifiedShellStore` and console contracts (not linked to the client). Bounded metadata/payload, exact inventory, local fixed drive and reparse-point checks, staging/reverification, explicit marker selection and returned-byte digest validation; no automatic rollback. Same-volume replace and OS durability are pending real Windows validation. Use the existing .NET 10 console project on a trusted host, including `-- --reparse` for symlink contracts. No .NET compile or execution here; see [audit](AUDIT-RC1.md).

## Android Ed25519 compatibility checkpoint

Lightweight Ed25519 verification is wired into the existing Android shell verifier without changing TLS or activating a local WebView shell. 18 verifier + 19 store JVM contracts passed with BC 1.80 on OpenJDK; Gradle pins 1.87, which was not restored or built here. API 26–32 and 33+ acceptance, production pin distribution and activation remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).


## iOS package/store candidate

`ShellPackageMetadata.swift` parses the strict KOT-SHELL-PACKAGE-1 grammar (20 Foundation contracts passed on Linux). `VerifiedShellStore.swift` provides bounded reads, exact inventory checks, CryptoKit-backed re-verification of candidate/staged generations, explicit selection and per-read digest checks. Its Linux typecheck used compile-only CryptoKit/ShellVerifier stubs; no actual cryptographic/store execution on Apple. Foundation atomic marker replacement still requires real OS/power-loss acceptance. Run grammar tests independently: `swiftc mobile/ios/App/ShellPackageMetadata.swift tests/ios_package_contracts.swift -o /tmp/kot-ios-package && /tmp/kot-ios-package`. WKWebView integration, independently distributed pins and compatible rollback remain open.

## Strict native package and verified staging store — development checkpoint

The Python exporter verifies independently authorized key fingerprint and exact bundle identity before copying only the signed inventory and raw worker. Run from a previously trusted checkout with the established cryptography dependency:

```sh
python -m scripts.export_web_shell \
  --static-root /staging/candidate/static \
  --signature /staging/release/web-shell.sig.json \
  --public-key /trusted/release-public-key.pem \
  --expected-key-sha256 EXPECTED_TRUSTED_FINGERPRINT \
  --expected-bundle-id EXPECTED_TRUSTED_BUNDLE_ID \
  --output /staging/release/verified-shell
```

The output must be new and outside the static tree. Strict ASCII LF manifest.kot contains KOT-SHELL-PACKAGE-1, bundle ID, key fingerprint, canonical base64 signature, raw-worker SHA-256, count, then one ordered bytes/hash/exact-URL record per asset. Asset filenames are SHA-256 of exact URL; worker.js is separate. The Java store rejects extra files, symlinks, malformed metadata, unknown identities and altered content, checks the staged copy independently, and installs into an app-private generation. Installation never selects it. Selection re-verifies against supplied authorization and atomically replaces a marker; load checks selection and package; reads recheck returned bytes. Prior generation is retained; rollback requires explicit separately authorized selection. Do not treat caller-supplied pins from an untrusted server as authorization. Store directory must be exclusively controlled by the app; concurrent malicious filesystem writers are outside this primitive's trust boundary.

Reproduce synthetic Python-to-Java tests with `PYTHONPATH=. python tests/native_shell_package_contract.py --bcprov /trusted/bcprov-jdk15to18-1.87.jar` (JDK supporting Ed25519). 19 isolated contracts passed. No loader, production key, pin distribution, native WebView activation, secure API transport, account migration, old Android provider, iOS/Windows store port, power-loss durability, storage retention/GC, or queue-compatible rollback policy is delivered by this checkpoint. These are still acceptance gates.

## Additional native verifier candidates

The iOS CryptoKit typed verifier and standalone Windows .NET/BouncyCastle 2.7.0 candidate use the same public-only vector as Java; Python validated the vector, Swift syntax parsed, CryptoKit/.NET execution pending. Windows candidate not linked into the native client or release package. See NATIVE-COLD-START-ACCEPTANCE.md for reproducible contracts and remaining trust/staging gates.

## Native Java verification primitive (development)

Native Java shell-verification primitive added, not yet invoked by WebView. Reconstructs the ordered protocol-1 identity, validates Ed25519 against independently supplied key and bundle pins, checks every asset and raw worker using bounded streams. 15 actual JVM contracts passed (OpenJDK 21.0.12.1, javac --release 17), including a Python cryptography public-only test vector. Exact source/test blobs c8ac474c877cfee0263d6f287ab6073350583489 / 1c0e96f145df261d036311535246e063bd64f7df. Android platform Signature Ed25519 is documented from API 33; API 26–32 compatible provider still needed. No minSdk increase, fallback to unsigned shell, production pin, native activation, runtime policy or TLS change. Trusted staging, strict JSON envelope decoding, atomic activation, queue-compatible rollback, Apple/Windows verifiers and real device tests remain open.

Reproduce the isolated contract from the repository root with a JDK supporting Ed25519 (Java 17+):

```sh
out=$(mktemp -d)
bcprov=/trusted/bcprov-jdk15to18-1.87.jar # independently authenticated local artifact
javac --release 17 -cp "$bcprov" -d "$out" mobile/android/app/src/main/java/org/kidontrack/app/ShellVerifier.java tests/ShellVerifierContracts.java
java -cp "$out:$bcprov" ShellVerifierContracts
rm -rf "$out"
```

The contract contains only a synthetic public key and signature. It is not a trusted production key. Android provider support: https://developer.android.com/reference/java/security/Signature .

This tool is release preparation, not a native runtime security feature. The existing protocol-1 SHA-256 integrity checks remain unchanged. No production key or release signature is included.

## Trust boundary

Use a previously trusted copy of the verifier and cryptography runtime, **not** a script obtained from the untrusted candidate being checked. Work offline on an immutable staged static tree. Verify the complete native distribution and server artifacts separately: this format covers only the web shell inventory and the raw worker, not every server file or dynamically fetched resource.

The signature is Ed25519 over ASCII domain separator `KidOnTrack web shell signature v1`, one zero byte, then the 32 binary bytes of the SHA-256 protocol-1 bundle identity. The identity hashes canonical sorted compact JSON (ASCII encoding) containing the ordered asset records and the worker hash. The detached JSON envelope contains the format, bundle ID, SHA-256 of the raw 32-byte public key, and canonical base64 signature. Only LF UTF-8 worker sources are accepted by the tool. Existing server identity parity is tested.

The signing key belongs on an isolated owner-controlled signing system, never in the server container, Git, client app, CI logs or release archive. Use encrypted PKCS#8 PEM and restrictive filesystem permissions; the passphrase is requested interactively, not passed on the command line. The key must be outside the verifier checkout and directory containing the staged static tree. Keep the staging tree immutable during signing and verification; the tool is not a defense against concurrent malicious filesystem changes.

## Sign a reviewed candidate

Run from the trusted verifier checkout with its established cryptography dependency. Example paths are placeholders; the output must not already exist. Key generation and custody are separate owner-controlled procedures.

```sh
python scripts/sign_web_bundle.py sign \
  --static-root /staging/candidate/static \
  --private-key /secure-offline/signing-key.pem \
  --ask-passphrase \
  --signature /staging/release/web-shell.sig.json
```

Record the reported bundle ID and public-key fingerprint in an independently authenticated release record.

## Verify the staged candidate

Obtain the public PEM key, expected fingerprint and exact allowed bundle ID through the trusted release/distribution channel, not from the candidate or family server alone.

```sh
python scripts/sign_web_bundle.py verify \
  --static-root /staging/candidate/static \
  --signature /staging/release/web-shell.sig.json \
  --public-key /trusted/release-public-key.pem \
  --expected-key-sha256 EXPECTED_TRUSTED_FINGERPRINT \
  --expected-bundle-id EXPECTED_TRUSTED_BUNDLE_ID
```

Exit 0 means the supplied static inventory and worker match the authorized identity and signature. Exit 2 means verification or signing failed. Do not install on failure. The exact expected identity is mandatory to avoid accepting an arbitrary previously signed version; authorized rollback must be a separate explicit release decision.

## Remaining acceptance

- Sign and verify the actual frozen release tree with the established dependency versions on the supported release-building host.
- Distribute and protect the root of trust independently in signed native clients; design key rotation/revocation and version compatibility. Do not add a downloadable trust-on-first-use key from the family server.
- Enforce verification before executing or activating a native local shell; verify downloaded bytes, preserve existing data/queue on failure, and test rollback. A service worker delivered by an origin cannot defend independently against a malicious replacement of its own verifier.
- Prove native cold start, browser/device lifecycle and performance separately. Existing HTTPS and offline protocol are unchanged.

Local isolated tests: `python -m pytest -q tests/test_bundle_signing.py`. These use synthetic assets and temporary test keys, not production signing material.

## Android signed-shell build inputs

For the actual frozen candidate, obtain the independent public key, its SHA-256 fingerprint and exact bundle identity through the trusted release channel. Use the existing offline signature/export procedure with destination `/trusted/staged-assets/kot-shell`. The parent directory must be a dedicated app-assets input. Do not distribute test fixtures as production builds. Example (replace placeholders using the authenticated release record):

```sh
cd mobile/android
gradle :app:assembleRelease \
  -PkotShellAssets=/trusted/staged-assets \
  -PkotShellKeyHex=PUBLIC_RAW_KEY_HEX \
  -PkotShellKeySha256=EXPECTED_FINGERPRINT \
  -PkotShellBundleId=EXPECTED_BUNDLE_ID
```

The APK must be signed with the owner-controlled application signing key. The server TLS identity is separate from shell trust. Do not use the test fixture signer for production. Legacy debug mode is for development only. No automatic migration of a legacy WebView profile; preserve it and do not clear pending data to make a test pass.

## iOS signed-shell build inputs

Export the independently authorized package into `mobile/ios/kot-shell` in a dedicated isolated build checkout (ignored by Git). Run XcodeGen after staging it. Provide `KOT_SHELL_KEY_HEX`, `KOT_SHELL_KEY_SHA256` and `KOT_SHELL_BUNDLE_ID` as build settings using the authenticated release record. Never use the CI fixture's ephemeral key for distribution. The resulting app must be signed by the authorized owner and tested on the exact candidate; inspect Info.plist pins and package contents. Do not clear an older profile to force migration. The `kot-shell` origin is not an HTTPS security context: only the native transport performs HTTPS with default TLS validation.
