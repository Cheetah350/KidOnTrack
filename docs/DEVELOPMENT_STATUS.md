# RC1 continuation — approved branding and hosting

**P1.1/P1.7 native physical-path parity (2026-12-05).** The native verifiers previously checked distinct literal URLs but not the signer's distinct mapped static-tree paths. Reject root/index alias, two versions of one script and manifest/static-manifest alias, even with valid independent signature and correct bytes. iOS parser and CryptoKit verifier share the path mapping; manual workflow compiles that dependency. No change to canonical hash, valid package format, pins, 8 MiB cap or TLS. Actual OpenJDK `javac --release 17` + BC 1.80: original 18 contracts passed; old verifier accepted all three new independently signed public-only vectors; corrected exact verifier/test passed 21. Actual Swift Linux Foundation: original 20 package contracts passed; old parser accepted all three new mapped aliases; corrected exact parser/test passed 23. Tested Git blobs Java `f1f3995d29c2b8581ee28f4d882967a0b619c47f` / `d0124e869412d7f00c31a0c1867508d63ee2192e`, Swift grammar `d0f346c8343a55e7f7c5d7de00a18f36fed28313` / `d268628fafb4d8365deb34b2703cc8ef3b5cc267`. iOS CryptoKit and Windows verifier changes plus matching public-only vectors are static-review candidates; Apple SDK, .NET and Gradle-pinned BC 1.87 not executed. This is grammar parity, not a demonstrated key bypass; signed OCR distribution remains open and no resource limit is raised. No CI or deployment.

**P1.5 iOS migration journal finalization (2026-12-05).** The final profile marker previously accepted an unrelated UUID while a legacy migration was pending. Bind migration finalization to the exact durable origin hash and profile UUID, reject missing/malformed/mismatched pending records, and refuse fresh setup while a pending migration exists. Fresh setup also rechecks the configured origin and erase flag after the asynchronous WebKit records query. No marker format change, no storage deletion, no new session privilege. Actual Swift Linux Foundation: original 25 checks passed; old journal accepted the new unrelated-ID fixture (fatal assertion), corrected journal passed 19 journal and 14 sessionless migration contracts (8 added). Exact tested blobs `11b7909fecd51cbd5f2f66f44137b5d21e72661f` and `526f3ec337dd141b92e1bd77c80eeb05b2e1ba53`. Runtime call-site changes reviewed statically only; Apple SDK, actual WebKit/Keychain and fresh-setup concurrency acceptance remain unexecuted. Process-local startup serialization is unchanged; no cross-process atomicity claim. No CI or deployment.

**P1.5 iOS empty expired-profile recovery (2026-12-05).** Previously even a verified legacy partition with no family snapshot or pending operation was blocked when its cookie was absent/expired. Allow sessionless migration only for a recognized empty state (explicit null, known generation marker, tightly validated language/theme/change metadata, no legacy snapshot or unknown fields) and only on absent/expired cookie or explicit same-origin normally TLS-validated 401. TLS, network, malformed cookie and other server errors are NOT interpreted as expiration. If either check finds a live session, require the same session token as before; no private data crosses without the existing confirmed account checks. Retain the source, verify destination/source again and clear any staged vault cookie for the sessionless result before committing profile mode. Sign-in remains required. Profiles containing family snapshots, conflicts or session-bound operations with expired/revoked sessions remain blocked and preserved; no automatic replay/re-sign or scope reduction. Actual local Swift 6.2.1 Linux Foundation: 11 existing journal and 14 new sessionless predicate contracts passed; Swift migration file syntax parsed; exact 31-case Node migration script suite rerun passed with IndexedDB double. Exact blobs journal `c6204f33f5449db9cc6a0f5222c126ee590724ae`, migration `7cc74b38a06a2186e5c41d449a7aed2511888ab7`, journal test `eb9eeb8820c9761762a76af26f7a83b74703bb62`. Apple SDK, real cookie/Keychain/TLS and cross-origin storage behavior unexecuted. No CI or deployment.

**P1.1 cache routing alias audit (2026-12-05).** A percent-escaped static path could skip the service worker entirely and `/static/index.html` could fall through although it maps to the signed root file. Classify same-origin public asset paths before the exact inventory route, deny decoded/normalized aliases, compare mapped physical paths to the selected manifest for unknown version/alias requests. Normal optional online OCR routes and API handling unchanged; this is not independent authentication of optional PWA resources. Actual Node 22.16.0: added nine alias rejection and two unaffected-route assertions to full persisted lifecycle suite; old worker fails first encoded path assertion, corrected worker passes lifecycle, bounds and 24 inventory scenarios with real Response/WebCrypto and synthetic network/cache. Python 41 signature/manifest cases also rerun successfully. Exact worker `52546d94db407952cf418d48cb03fab94dd3b665`, lifecycle `a47fe3529ef36dee39cfd3247a1d35d191333140`. Real browser/provider normalization and actual server request path integration remain unexecuted. No native OCR packaging, CI or deployment.

**P1.1/P1.7 shared shell manifest audit (2026-12-05).** Server previously accepted 19 test cases rejected by the signing/native contract or malformed inventory handling, including root query, noncanonical asset queries, duplicate physical paths, missing root, invalid inventory type, CRLF/oversize worker and redirected files. Move manifest construction to one bounded pure-Python implementation used by server and signer/exporter; keep direct signing CLI and module invocation, Ed25519 format, canonical hash and 8 MiB asset/worker limits. Service worker manifest validation now matches this grammar and refuses duplicate mapped paths; request interception stays separate to avoid wrong-version requests falling through. Actual local pytest 41 passed (28 new cases + 13 existing signature/export cases; old implementation failed 19 of the 28 new cases). Real ephemeral Ed25519 and filesystem fixtures, not a full API checkout. Node 22.16.0: 24 manifest grammar cases passed (old worker fails), full existing shell lifecycle and bounds suites passed against the corrected exact worker; synthetic CacheStorage/network, real Response/WebCrypto. Exact blobs server `2354d36aa20888470c66b5abae395cc93a0f6fab`, signer `963fb0378827f8c1da02efa5cf35fc79387ffb66`, worker `0b40eb7264a9b235cd8431c391921e3b9b362d93`, pytest `fb793e667d553158ee88a63a9af38a4a141e35d5`, JS `115306a240155cba34b9fe09d558557fb2a20d33`; unchanged lifecycle `a7806a7b95eb4dd7f5180f223a083137a5a50a03`, bounds `b8f140721b284923d78d02ae61aab9c5e1b68520`. No actual candidate full-tree export, browser/native/production signing or CI acceptance. This does not resolve optional signed OCR distribution or native migration/transport gates.

**P0 native/shared backup and bounded response audit (2026-12-05).** The direct backup click bypassed the common authenticated administrative preflight/session-generation guards; delayed bytes could be downloaded by a different account. Require the current nondelegated parent, confirmed online state, no redirect, expected binary content type and unchanged account/epoch/generation after each await, then create the download; suppress stale errors and revoke the blob URL. Server authorization remains unchanged. Shared native transport now enforces the existing 16 MiB decoded-byte bound (the old encoded-length bound accepted MAX+1/MAX+2), checks base64 and response MIME metadata, and decodes fixed 16 KiB character chunks without materializing the full decoded JS string/iterable. No increased native cap or streaming claim. Actual Node 22.16.0: 12 backup guard scenarios on exact extracted helper/guard fragment `072199cb4b0b6f92bdf56fdabd50de8abd73b78d` and persisted test `b6546005152514f281bbf792166c17b6b3e977e7`; full native adapter suite with real Response/Uint8Array and synthetic bridges/storage passed on exact blobs `b7d61f467e96fdd000558aa7a336b03096c0db0a` and `1feab447cf5392692043a9b98edd04f31b9f33d6`, including full 16 MiB byte comparison, 16 MiB+1/+2 rejection, chunk edges and malformed data. Old adapter fails the expanded test. Syntax check passed for adapter. Full app/browser, actual downloads in native WebViews, native builds and large-backup streaming remain unverified/open. No CI or deployment.

**P0/P1.5 iOS migration consistency audit (2026-12-05).** The previous migration accepted duplicate operation IDs across pending and conflict lists, false-valued legacy conflicts, and a null-valued occupied IndexedDB record as absent. It could also combine localStorage metadata with a state read while the local markers changed. Refuse these inconsistent inputs; compare localStorage again after the asynchronous state read; re-read the legacy source and revalidate the same session token after verified target readback, before writing the vault and committing the final marker. Retain the source unchanged. This detects observed changes, not a cross-origin atomic transaction or a guarantee against a concurrent legacy writer. Actual Node 22.16.0: existing 26 checks passed before changes, expanded 31-check suite fails on old code (duplicate pending/conflict ID), passes on exact corrected Swift embedded script and test blobs `49447cd2d199ea7bfe032dcbab060fe3da530964` / `681cb16c38050858b806448cdc9be0af28011c79` with asynchronous IndexedDB double. Swift syntax parsed successfully; Apple SDK, real origin migration and Keychain not executed. Expired/revoked legacy sessions remain blocked with source preserved: old capabilities are session-bound and must not be re-signed or displayed without authorization. No CI or deployment.

**Native integration audit follow-up (2026-12-04).** Common signed transport now bounds the storage readiness probe to 12 seconds and catches opaque-origin accessor failures; late storage open cannot report readiness. Theme and calendar sessionStorage accesses are guarded so they do not prevent the fail-closed storage screen or conceal a successful OAuth finish. OAuth callback in native transport mode explicitly completes storage readiness before invoking the scoped bridge (external-provider navigation remains unresolved; not end-to-end OAuth acceptance). iOS resets document readiness and epoch on provisional navigation/renderer loss and accepts bridge messages only after commit; auth transitions reject concurrent requests. Actual Node 22.16.0 full adapter regression passed with synthetic bridge/storage doubles, including positive probe, opaque origin and late open after timeout; worker syntax checked. Tested source blob `3d77698a2e14e093dfd9fc40a7783e9675d91ad9`, test `af0297595ae936cf13805407acca2d3b7a9abf87`. Other changes reviewed statically, native SDK and renderer behavior unexecuted. No changes to server-side authorization or TLS. No CI or deployment.

**P1.5 iOS cross-origin legacy migration candidate (2026-12-04).** Signed startup first verifies the authorized generation, then migrates the previously blocked legacy association using native-owned inert WebKit documents with network-blocking content rules, document nonce and exact origin checks, isolated-world script execution and no family page/bridge. Copies only the current offline IndexedDB state and explicit existing localStorage keys (generation, change, legacy-v2, language/theme), checks account, revision and pending/conflict IDs, refuses unknown legacy-v1, unknown stores, oversize (8 MiB), wrong generation or mismatched target; never deletes source or overwrites a different target. Migration requires a still-valid secure legacy cookie and authenticated HTTPS `/api/me` matching the cached account, no redirects; session copied natively to Keychain only after a fresh target WebView reads identical serialized content. Bounded journal preserves migration UUID across retries, final marker last; legacy mode cannot open a partially migrated profile in this candidate. No production trust or infrastructure change. Actual local Node 22.16.0: 26 tests passed using the exact embedded storage script and asynchronous IndexedDB double, exact source `f5e91caed15122407735761bdf156428fcd4dc31`, test `a004fe9972214312848af4dd0e7c798b210f935c`. Actual Swift 6.2.1 Linux Foundation: 11 migration journal filesystem checks passed, exact source `66c190ce61e5c38b2c0e27dd760f84f296196fae`, test `1a442367dc030fe0d534a842ae4fdc6777f32e43`; migration Swift syntax parsed, not Apple SDK typecheck. **Blocking:** `loadHTMLString` origin/partition, content-rule behavior, custom-scheme persistent storage and real Apple cookie/Keychain lifecycle have not been verified. Failure must preserve old data; expired/revoked legacy sessions, unrecognized legacy-v1, oversized or ambiguous empty exports remain blocked for safe recovery. No claims of completed physical migration. Source is retained until explicit reset; no background automatic deletion. No CI or publication.

**Android cache-only profile migration candidate (2026-12-04).** Signed startup verifies the bundled shell first, then uses two native-supplied inert `loadDataWithBaseURL` documents at the unchanged family HTTPS origin, with ordinary network, service-worker network, file/content loads and all navigation blocked; no server HTML or application bridge. First phase unregisters same-origin workers and removes only `kidontrack-shell-*` CacheStorage entries; second newly created document requires no registrations, shell caches or controlling worker before the signed-profile preference commits. No cookie, IndexedDB, localStorage or unrelated cache reads/writes; no automatic profile wipe. Provider missing the secure origin/storage/bridge behavior, timeouts, interrupted cleanup and unknown origin fail closed. Local Node 22 complete migration script contracts passed with synthetic service-worker/cache doubles on exact script `f3618dd31020dfaa550ed1a1d98f197dc96ebce0` and test `fbd628bd1879454bdc5d4c153d5ab772a92fa9b7`; no WebView/real worker or queue acceptance. Android provider/API26+ behavior and actual cookies/queue retention must be validated, especially interruption and active worker handling. iOS cross-origin legacy migration remains blocked. No CI or deployment.

**Windows cache-only profile migration candidate (2026-12-04).** Instead of blocking every existing profile, signed startup verifies the exact bundled shell, initializes an empty WebView2 using the unchanged profile, clears only `ServiceWorkers | CacheStorage | DiskCache`, atomically commits the profile-mode marker, attaches verified resource routing, and only then navigates. No `AllProfile`, `AllSite`, cookies, IndexedDB, localStorage or queue clearing in this path. Failed/interrupted cleanup leaves the profile uncommitted; explicit legacy erase marker and redirected entries are refused. Added console contracts for deferred marker, retry, preserved sentinel/settings and downgrade refusal; .NET and WebView2 unavailable, these C# tests and actual browser migration are unexecuted. Removing old registrations also removes their push subscriptions; native notification acceptance remains open. Android/iOS legacy migration still blocked rather than clearing user data. No CI, deployment or new feature.

**iOS signed runtime integration candidate (2026-12-04).** The existing RootView/SecureWeb startup now loads the independently pinned bundled generation and registers a public WKURLSchemeHandler for `kot-shell` (stable per-family host derived from the exact HTTPS origin). No HTTPS interception or private entitlement. Native scoped fetch uses the public WKScriptMessageHandlerWithReply API, only main-frame signed documents, explicit `/api/` paths, bounded JSON requests/responses, no redirects and default URLSession TLS. Same server cookies/CSRF/authorization; the host-only HttpOnly/Secure/Strict cookie is validated and persisted in a device-only Keychain record bound to profile UUID and exact server origin, not returned to JS. Session epochs guard late responses. No administrative writes are persisted or replayed by the bridge. Shared UI uses the adapter only for signed iOS, checks actual localStorage/IndexedDB access before API use, and preserves cryptographically random UUIDv4 operations when randomUUID is unavailable. Existing legacy profiles are refused without erasure, not silently migrated across origins. Release build requires independent pins and bundled public package; manual CI includes an ephemeral-key signed simulator compile/package check. **Actual local tests:** Swift 6.2.1 Linux Foundation origin/API/cookie contracts passed on exact blobs policy `5b7f8c44ddaa251a001dc4f20c5ce956c1469c77`, test `f15010e04a8c9d64e9dc37f879a20dd9238d5a2d`, PrivateOrigin `09aa345fddea7ea65b1840577938e544ca601370` (before adding enum cases), metadata `0504866480509a84e738ff13df5c226e64132b5f`; runtime blob `a51589f48ed9ee96b253244d30f3aca1acee34e3` syntax parsed only. Node 22 adapter contract passed on exact `98a192054d8d7235ed5d2cae29b433d9c9282bdc`/`fbefaefd83ec79c5c65c416cc5938023cde04927` with synthetic bridge and unavailable storage, not real WebKit. **Open gates:** Apple SDK build, actual custom-scheme IndexedDB durability across restart, Keychain/session/cookie lifecycle, server integration, offline queue replay, storage capability in iOS 16.4+, migration, dynamic CA Android, release pins. Signed iOS optional OCR vendor files are denied rather than executing unsigned server code; OAuth external navigation and Web Push are not validated, so no release acceptance or scope reduction. Backup bridge response is bounded at 16 MiB; larger backups require separately tested streaming path. Abort rejects JS result, not a guarantee of cancelling already dispatched mutations. No CI, deployment or new feature.

**Windows native runtime integration candidate (2026-12-04).** The Windows client now references the existing Verification project, uses independently compiled release pins to bootstrap the exact bundled signed package, and attaches WebView2 WebResourceRequested for all source kinds before the first navigation. Exact signed root/static/OAuth callback resources are served from verified bytes with CSP/MIME/no-store; missing resources fail closed; actual API requests remain browser-owned HTTPS with the existing cookies/CSRF. Legacy profiles and downgrade to legacy network-only mode are refused without erasure. New signed profiles suppress PWA service worker registration; optional online OCR remains outside independently signed core as in Android. Release publish requires trusted package/pins and includes the package directory; existing manual Windows CI now builds an ephemeral-key development fixture, not a production distribution. Added C# route parity, profile isolation, startup, marker recovery, packaged repair and unrelated queue-sentinel regression source to the existing console suite. Pre-commit review corrected malformed MSBuild pin-validation conditions. Exact project XML and pin-pattern/target-path assertions passed locally (blob `1b778435d8157fc0830fd77670de1533beeab86c`); not MSBuild execution. No .NET SDK or WebView2 available locally; these C# tests, build, actual renderer/queue behavior, dependency restore/audit and physical acceptance are UNEXECUTED. No production key, profile migration, TLS change, CI dispatch or deployment. iOS remains separate: public WKURLSchemeHandler cannot intercept HTTPS.

**Android native runtime integration candidate (2026-12-04).** Signed-mode `MainActivity.open` now opens the real independently authorized bundled shell through the existing verified store, before creating/loading the WebView; exact asset reads are routed under the previously configured HTTPS origin. Real API requests retain browser TLS, secure cookies, CSRF and same-origin semantics; no native cookie/token export, arbitrary HTTP bridge or certificate exception. New signed profiles suppress PWA worker registration and reject worker requests; root/static requests never fall back to server bytes on missing/invalid assets. OAuth callback and license assets now included in signed inventory, optional online OCR vendor files still use ordinary TLS and are outside independent signature scope (not protection from an adversarial OCR server). Existing legacy profiles are deliberately refused rather than silently migrating/erasing queues or allowing an old controlling worker; an explicit reviewed migration remains open. Signed debug requires independently supplied build pins and assets; release pre-build rejects missing inputs. Manual GitHub CI adds an ephemeral-key debug fixture build and JVM actual-tree startup/marker recovery, not a production key or release. Local OpenJDK `javac --release 17`: 33 route and 11 bounded package-copy contracts passed on exact blobs (route `0d3f2d55c7286c9eda3c524c8ab219bed2356fbd`, route test `218b53229090e36bbeebdde20209671a79d92ade`, copy `a3cbeb97f056f015a31005d0fbb4665c5c98edaa`, copy test `37b241774b9ceb566be5af4331b13af1d2d8c14f`, PrivateOrigin `14bb90dff6ae57448c08d962a5b9d6c9624c1a28`). No Android SDK build, WebView execution, actual-tree bootstrap test, migration, production pins or dynamic CA enrollment validated. Native WebView feature/provider support and physical/offline/account/replay acceptance remain open. No Windows/iOS runtime activation in this tranche; iOS public scheme handler cannot intercept HTTPS. No CI or deployment.

**Actual release-tree preflight (2026-12-04).** The pinned Git tree and static inventory contain 116 declared resources (2,427,424 bytes in the tree), all present. The OAuth return document referenced the obsolete `090dev` stylesheet, which the current service worker's exact-path policy refuses; use the root document's current stylesheet version. Added pytest checks for exact main-document assets, callback stylesheet parity, PWA icons, catalogue, all 34 active locale files and selectable SVG icons, and real release-tree sign/export parity with the server manifest. The existing manual Android package contract now also exports the complete candidate using an ephemeral test key, installs/selects/reopens it and rechecks every asset and worker in the JVM store. New Java contract compiled and passed locally against a two-asset synthetic signed package with BC 1.80; full actual tree and BC 1.87 execution require the complete checkout/manual CI. Python new test syntax compiled only. OAuth and separately vendored OCR resources remain outside the signed offline inventory; no claim that arbitrary online code is independently authenticated. No production key, client loader or TLS change, CI dispatch or publication. Native runtime acceptance remains open.

**P1.3/P1.5/P1.7 signing and storage audit (2026-12-04).** The signing CLI previously accepted seven tested URL forms that the native exporter rejects. The signer/exporter now share the existing strict native ASCII grammar, including maximum 1024 characters, canonical root and manifest, and nonempty single query. No format, identity or key change for existing valid inventories. A previously loaded Android generation could follow a redirected store root with intact signed bytes; root canonicality is now rechecked before staging, marker reads, recovery, selection and returned-byte reads. iOS rechecks its canonical root before serving previously loaded assets/worker as well as store operations. Actual local validation: 13 Python pytest cases passed (7 failed against the exact old signer; real ephemeral Ed25519 export); complete Java store contract against two Python-exported synthetic signed packages passed with OpenJDK 21, `javac --release 17`, BC 1.80; before fix the new root test reproduced an accepted redirected asset. All existing store assertions retained. Gradle BC 1.87 not available locally. Swift syntax parsed, CryptoKit/store test not executed. Exact tested code/test blobs: signer `0d715dae981fe03906257b96aa31d106e105836a`, exporter `ee5bffc612e061b6a1b7096b4d3428a3224d6e07`, pytest `24a0b1765a8c60dcb01df9fc698fc38a9b4f0b34`, Android store `bdf06d89030968668606e508a5c886c02189d0f9`, verifier `62b5a581d76d83e8ced988e7b3f6370559519b7e`, Java contract `e447c7adff3a4c1bfc31671599fe953dbf659621`. App-private exclusive filesystem assumption unchanged; this is not protection against concurrent malicious writers. No production trust pin, native loader activation, transport/queue migration, CI or deployment. All corresponding acceptance gates remain open.

**P0 stale-session response audit (2026-12-04).** The shared API helper could process a late 401 from a previous account, calling `resetSession()` and deleting the current account's offline data, or surface stale success/network errors. Guard dispatch and response/body processing using account identity, local session epoch and existing offline generation marker; discard stale results without resetting or marking the current connection unavailable. Current-session 401 behavior unchanged. Suppress stale render errors. Node 22.16.0: 14 targeted deferred-promise scenarios passed using the extracted candidate API functions and synthetic account/network/storage state; no full browser/session acceptance. Add regression to `scripts/check.sh`; no CI run. In-flight requests already sent and browser-managed cookie changes are not cancelled by this guard. Native activation and independent audit remain open.

**Cache audit follow-up — actual full local Node suites (2026-12-04).** On exact `cf0744e` worker/test blobs, bounds passed but lifecycle reproduced a consumed `Response.clone()` on the retained cache double. The previous exact worker/test pair passed on the same Node 22.16.0 runtime. The double now stores independent immutable byte/header snapshots, consumes the put body and returns a fresh Response on match, matching CacheStorage semantics rather than chaining tees. All prior assertions retained; added checks for installation headers and unknown MIME suffixes (including prototype property names). Production installation now normalizes verified response metadata before storage, as repair/serving already do. Both complete persisted Node suites and worker syntax check passed on exact blobs `14b2f7be1c40886a35794c0e820b6fa04f12b4f0` (worker), `a7806a7b95eb4dd7f5180f223a083137a5a50a03` (lifecycle), `6579f8d32640395bc0f22c7bd61c957619d01bb0` (bounds). Real WebCrypto/Response, synthetic storage/network; not real CacheStorage or browser acceptance. Chromium loopback preflight retried and blocked by ERR_BLOCKED_BY_ADMINISTRATOR; no bypass. No CI, native activation, release or change in requirements.

**Stabilization audit (2026-12-04): P1.1/P1.2 and offline synchronization.** Verified shell responses now rebuild mandatory CSP, MIME and security headers from the known public inventory after hashing the body; arbitrary cached Refresh/Location/Content-Encoding or missing CSP is not propagated, including on exact online repair. Existing cache validation, marker selection and queue behavior retained. Successful online child actions affecting a window (task completion/undo, personal tasks, checklist steps, material/readiness, structured checks, rewards and preferences) now use the existing post-commit family refresh signal; the actual calendar apply route also triggers it. Failed/read-only requests and safe replay/delivery/ack are excluded. This remains a best-effort post-commit signal with existing periodic refresh fallback, not atomic invalidation; successful no-op child writes may trigger a redundant refresh. Tests actually executed locally: 26 pytest route-classification cases using extracted pure functions; 91 Node 22 assertions on extracted response helpers with real Response/WebCrypto. Added complete worker lifecycle/bounds and backend CSP parity assertions, and multi-device/parent integration regression; these persisted suites have not yet been executed against a complete checkout. No signature or native activation change, no schema change, CI, deployment or new feature. Independent signature/trust and native/physical acceptance remain open.

**RC1 feature freeze / stabilization (2026-12-04).** No new functionality. Corrected stale H03/H08 acceptance rows to V21 and 30 rolling days. Added populated V20→V21 migration/restore integration test preserving material IDs, quantities, check states, action history, custody baseline and session revocation. iOS signed-store candidate now rejects dangling marker symlinks and rechecks the private root before install/select/load; manual macOS workflow now runs full synthetic signed-generation store contracts. Five actual Foundation marker-destination checks passed on Linux; new Swift contract syntax parsed and Python migration test fragment compiled locally. Full CryptoKit/store execution and integrated migration test remain pending; full Git checkout blocked by DNS. No native runtime activation, TLS change, production key, schema increment, CI trigger, deployment or release. All eleven priority acceptance rows remain open.

**V21 continuation (2026-12-03):** reconstructible recorded custody configuration, explicit shared-trip reservations and immutable material-usage classification, 34 dictionary updates. Four isolated Python tests and 12,944 V8 assertions passed; full integration, migration/restore, physical and native acceptance remain open. See [the priority tracker](RC1-PRIORITY-TRACKER.md).

**V20 continuation (2026-12-03):** stable-ID offline activity/transfer checks and read-only parent projection, recurring directional transfer policies/reminders, persistent annual holiday proposals with explicit confirmation, bounded pinned-generation recovery discovery on three native stores, and localized help. Additive migration and new integration contracts; actual isolated 3 Python tests and 12 V8 assertions passed. Integrated, native, physical and migration/restore acceptance pending. See [the eleven-priority tracker](RC1-PRIORITY-TRACKER.md).

**Cross-priority continuation (2026-12-03):** native verified-generation reads and CA record candidate; recurring checklist policies, activity reminders and stable-ID summary; explicit named-holiday batch and account-based transport overlap. Four additional draft-language fallback corrections. See [the eleven-priority tracker](RC1-PRIORITY-TRACKER.md) for precise evidence and remaining gates. No integrated release acceptance.

**Archive quota and bounded catalogue browsing — 2026-12-03.** B12/P1.9: limits of 500 active material IDs and 100 active structured models apply to creation and restoration, not historical archived identities. Preserve archived records and all snapshot references; no automatic deletion or reuse of IDs. Indexed active-only views and separate archived ID-cursor pages (20 default, maximum 50); legacy combined endpoints return explicit HTTP 413 before sorting an oversized archive, not silent truncation. Archive sections lazy-load, replace pages, permit explicit restore and preview of archived models; existing labels reused. Additive indexes only, schema V19 retained. Actual isolated FastAPI/SQLite pytest: 34 passed in 2.55 s; expanded catalogue quota regression traversed 499 archived materials and 100 archived models, checked active-only bounds, role restrictions, creation and restoration at limits and reactivation after a slot is freed. Exact tested catalogue module `763d8d2c7329dd5a40aca1155718e0ee318f8572` and test `e52839a34999a0099d0dfb8e5e271556fcab0790`. 28 V8 assertions on the complete structured-packing and archive page helper test via adapters (16 existing + 12 new); complete candidate JS syntax checked, no DOM/browser execution. Full integrated API, concurrent archive paging, NAS CPU/RAM, disk growth, native and CI acceptance remain open. No schema downgrade, offline grant, native trust or release change.

## First-release audit corrections — V19 (2026-12-03)

**Pre-release audit correction — first public release (2026-12-03).** Owner explicitly excludes rollback to older distributed server releases. CI no longer fetches unavailable historic V5/V14 Git commits. Synthetic schema migration and current-version backup/restore remain mandatory; local verified-shell recovery/controlled generation rollback and preservation of queues are distinct requirements and remain. The optional historical utility now expects V19 but is not a release gate. Release metadata test now checks the content-addressed cache and exact injected bundle ID, not an obsolete fixed cache label. Browser job independent of backend tests, Chromium path configurable, real shell lifecycle and locale runtime contracts scheduled; Android exact Gradle BC 1.87 Java package/TLS contracts, Swift CryptoKit/grammar and Windows signed-store console contracts added to manual workflows. No CI triggered; hosted dependencies, SDKs and all runner executions remain pending.

V19 adds a nullable transfer context-history watermark plus child/entity/history index. New confirmations store the watermark; a later recorded custody/event/options edit invalidates the snapshot even after edit/revert. Existing V17/V18 snapshots with unknown watermark remain readable and cancelable before departure, never silently reauthorized. This is deliberately conservative per child, may invalidate otherwise unaffected lists, and is not exhaustive historical reconstruction; changes outside tracked history still require additional coverage. Event-options changes now append distinct history and bind activity revision; integrated route and history display not run. New /page endpoints on both checklist types use child/date-bound exclusive (at,id) keyset cursor, default 20 max 50; legacy bounded list unchanged for compatibility. UI renders one page, first/next navigation, avoids old form responses closing/replacing a newer form, refreshes Tomorrow's civil range from server day and polls when open. Exact immediately preceding identical child check can be retried without additional mutation/history, only while still authorized and future; older, changed, or ambiguous operations remain conflicts. Not a general offline operation receipt/grant. 34 isolated pytest passed in 2.26s (3 new), real FastAPI/SQLite and synthetic auth/plan fixtures; exact module/test hashes verified. 23 V8 page/editor lifetime assertions on actual source with DOM adapters, full JS syntax checked; not a real browser. 68 localized labels added across all 34 active dictionaries, structural verification only. V18→V19 populated fixture/current restore and event-options integration source pending full CI. B10 actual performance, B12 catalogue archive quota, robust midnight/device/browser acceptance, stable offline ID grants, recurrence, reminder aggregation and native P1s remain open. No schema downgrade, deployment, release, tag or public change.

## Structured checklist history (2026-12-03)

Detailed event/transfer history now has bounded read-only APIs and lazy paginated UI, owner/parent access, cancellation history, immutable revision cursor, no actor account IDs in responses. 31 isolated FastAPI/SQLite tests passed (2 new), 14 V8 assertions, six existing locale labels present in all 34 dictionaries. No schema change; V18 remains current. Integrated API/browser and native acceptance remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Structured activity checklists — V18 (2026-12-03)

Parents can explicitly assign structured equipment models to selected visible upcoming one-off activities for multiple children, with a revision-bound preview and atomic confirmation. Stable material IDs, quantities, independent snapshots, child-only online check/uncheck, cancellation and retained history. Edited events become read-only even after edit/revert; a rescheduled occurrence requires a fresh review. Existing name-based event material and offline operations are unchanged. Seven new isolated FastAPI/SQLite tests passed alongside the 22 catalogue/transfer tests; 23 V8 selection/timezone assertions passed (13 activity, 10 transfer). Three new and three revised localized fields across all 34 active dictionaries. Full app/migration/restore, browser and device acceptance remain pending; recurring assignment, cross-occurrence ID deduplication, relative reminders, detailed history UI and offline grants remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Household transfer checklists — V17 (2026-12-03)

Parents can select real upcoming direct household transitions and explicitly confirm per-child snapshots from structured packing models. Revision-bound preview, atomic writes, distinct material IDs, quantities, child-only online check/uncheck, cancellation and retained history. Stale or past transfers cannot be checked. The Tomorrow view shows progress and stored historical snapshots; no automatic recurrence, relative reminders, structured event assignment, detailed action-log UI or offline grants yet. Seven new isolated FastAPI/SQLite tests and all 15 catalogue tests passed (22 total); 10 V8 helper assertions passed. All 34 dictionaries updated. V17 init/restore and migration regression source updated; full application, real planner/auth, DOM, migration/restore and physical acceptance remain unexecuted. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Structured equipment catalogue — V16 (2026-12-03)

Stable material IDs independent of names, categories and quantities in reusable structured draft models, optimistic revisions and reversible archive/restore. Existing legacy templates, material labels, event checks and queued child operations remain untouched. Separate admin UI and API, no assignment to events/transfers yet. 15 actual isolated FastAPI/SQLite tests passed; 16 V8 helper assertions; nine new keys in all 34 active dictionaries, English fallback for unreviewed beta notices. Migration/restore source updated to V16; integrated app/migration/browser and physical acceptance pending. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Windows store and family household filter — 2026-12-03

Standalone Windows signed generation store and tests added; no .NET SDK, so compilation and execution remain pending. The production client is unchanged. Family agenda now filters effective start-of-event custody by child/home ID and preserves overlap flags, with separate conflict/unassigned statuses. 11,131 V8 assertions and three isolated SQLite fixture tests passed; all six reused labels exist in all 34 active dictionaries. Full API/browser/native acceptance, transport responsibility, historical custody reconstruction and authorized shell activation remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Vacation split review checkpoint — 2026-12-03

Mandatory preview revision, effective household and complete interval validation in family timezone, preserved linked rule IDs and read-only exact no-op confirmation. Eight SQLite fixture tests pass; integrated API/DOM acceptance remains pending. Named annual holidays and transfer checklists remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).

## Android Ed25519 compatibility checkpoint

Lightweight Ed25519 verification is wired into the existing Android shell verifier without changing TLS or activating a local WebView shell. 18 verifier + 19 store JVM contracts passed with BC 1.80 on OpenJDK; Gradle pins 1.87, which was not restored or built here. API 26–32 and 33+ acceptance, production pin distribution and activation remain open. See [audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md).


## Calendar grid and exact-source validation — 2026-12-03

Family calendar now displays a bounded graphical civil-day grid (one day, rolling seven days, actual calendar month), month aligned to locale week start when available, selected-day detail and activity-type checkboxes. Multi-day events appear on every overlapping family civil day, with exclusive end and DST-safe timezone projection. Only two preview chips per day; full cards only for selected day. Existing per-child conflict and sibling simultaneity flags are retained even if an activity filter hides another event. No new locale keys or server writes. This is a day-grid, not an hourly time-axis/transport solver; home filtering and physical browser/DOM/layout acceptance remain open. See [the audit](AUDIT-RC1.md) and [priority tracker](RC1-PRIORITY-TRACKER.md). All native, integrated, language and physical acceptance gates remain open.

## Follow-up audit — 2026-12-03

Cache audits now consume a single response stream, cancel retained invalid bodies, enforce exact protocol-1 manifest fields/types and permit offline reinstall only after verifying the entire exact generation. Packing batch confirmation binds event history and displayed child name. Custody review binds target-rule history and treats exact no-op confirmation as read-only, without history or device refresh. All legacy protocols and the eleven-priority scope remain unchanged. See [the audit](AUDIT-RC1.md) and [the retained priority tracker](RC1-PRIORITY-TRACKER.md). Targeted isolated evidence only; full acceptance remains open.

## Targeted audit continuation — 2026-12-03

See [AUDIT-RC1.md](AUDIT-RC1.md) and [the retained eleven-priority tracker](RC1-PRIORITY-TRACKER.md). Six findings corrected in source; iOS store candidate added. **Evidence — targeted audit continuation (2026-12-03):** 21 Node 22.16.0 assertions on exact 1977-character bounded-response/marker fragment (FNV64 `b63e27bb45b05245`, test blob `f5cc82fdac07f9c02a85fd1b7397ea6e4ecbb4a7`); 14 Node assertions on exact 767-character custody form reader (FNV64 `06335604d4d1cd17`, test blob `2fbc5fba2de1fcd9675c390fd0bcc946e15855d3`); four pytest tests on real SQLite with extracted exact `db.connect/tx`, refresh policy and `planner.agenda` functions (FNV64 `f85560ef62169258`, `3be6822079ecb59e`, `232b2d71bd0fe1b5`; test blobs `d335361c7e742b39645e888cedd0828b321c1156`, `40e8539b8061ff56a3dd2a7d23c4752a9f0dbe7b`); planner event/context/occurrence dependencies were synthetic doubles, not an actual app integration. Swift 20 actual Foundation grammar contracts passed on exact blobs `0504866480509a84e738ff13df5c226e64132b5f`/`1a3f6d2dbfa132b8d163db7c478ebbcd83edda6d`; iOS store exact blob `050eb9971c3829afccff860f9abc149aa85e6048` typechecked on Linux with compile-only CryptoKit/ShellVerifier API stubs that trap if executed. No crypto/store runtime was tested by that typecheck. V8 syntax check on candidate extended.js, worker and JS tests. Expanded full shell lifecycle test, real-app device notification regression and modified packing fixture tests added, not rerun here. No actual platform build, browser acceptance, full suite, deployment, release or workflow run.

## Eleven-priority continuation — 2026-12-03

- Packing: bounded future one-off event selection across children (31-day horizon, 20 target cap); preview binds template revision and exact event snapshots, confirmation is all-or-nothing, existing labels/checks remain. No automatic application to recurrence, transfers or past events; no structured material-ID migration.
- Custody: transactional preview rolled back including audit triggers, token binds source revision/proposals/scopes/computed segments, explicit confirmation; copy to up to 20 children with selected homes and future start, changing recurrence reference. Copies reject ambiguous context in the reviewed 93-day horizon; existing edit API retained. No effective-dated history guarantee or long-range recurrence proof.
- Family agenda: parent-only multi-child projection (20 children, 1–31 civil days, 2000 aggregate events), day/week/month selection and grouped chronological rows. Distinguish sibling simultaneity from per-child planning conflicts; do not infer transport responsibility. No new offline administrative mutation.

**Evidence — continuation 2026-12-03 (synthetic data only):** Node 22.16.0 ran both complete existing shell suites (worker `5d09ec62382c73c0b43c03b89f83795b8f943c5f`, test blobs `78727b6e43b73dc193676812c88f1e88419451a5`, `3d1fef9888c07215d99d74365025c7931440abdb`), PASS with real WebCrypto/Response and cache/network doubles. Chromium 144 launched via Playwright but the first loopback navigation was refused with ERR_BLOCKED_BY_ADMINISTRATOR; no policy bypass and no browser lifecycle assertion passed. Reproducible browser test blob `e5ccdc8607b4b101ae5d3b07a5c73665f2230ccf`. Combined pytest: 16 passed (10 packing, 6 custody), SQLite with synthetic event/planner fixtures; packing core/test `ea0c65ad25187e20ec89d81dbee47ee810e0d19e`/`277c195445248a9f90e71c94e105f08d5d8ef612`, custody core/test `addc00628606bc2076de5a7deb4df4560755eed2`/`c959d99c49e721738c0f81022fe93ae3a2781ae1`. Python-exported synthetic Ed25519 packages and Java store: 19 OpenJDK 21 contracts pass (exporter `59dcd26574f6454a6baffc0f160e751db1d10129`, store `381befc6339eddb8670022db16d59c8f852d68bc`, contract `1020d4d2fd598b1ee4bc8f230bde34b207a79abc`, runner `19515df3798f0d101e24b35ff3999da486edb94c`). No production keys. V8 syntax and 9600 oracle comparisons/400 filtering cases on candidate timeline helper (`b3e41f00cbab13c761b9b22abcfa170bfb440860`); structural checks on all 34 updated dictionaries. New real-app API tests and persisted expanded JS/localization contracts added, not run as an integrated suite. No native SDK build, real-device run, full localization acceptance, CI, deployment or release.

See [RC1-PRIORITY-TRACKER.md](RC1-PRIORITY-TRACKER.md).

## Eleven-priority continuation (2026-12-03)

See [RC1-PRIORITY-TRACKER.md](RC1-PRIORITY-TRACKER.md) for all eleven original rows, [NATIVE-COLD-START-ACCEPTANCE.md](NATIVE-COLD-START-ACCEPTANCE.md) for platform acceptance. This tranche advances several independent workstreams without claiming complete native architecture. **Evidence (2026-12-03, isolated, synthetic data only):** 12 Node 22.16.0 assertions on the exact new bounded response fragment (1579 characters, FNV64 `fefdeae88757cad2`) with actual Response streams and WebCrypto; 6000 overlap comparisons against a quadratic oracle and child filtering/packing progress checks on the actual candidate JavaScript helper in V8; syntax compilation of six candidate JavaScript files in V8. Eight SQLite assertions on exact `custody_revision.py` blob `ef3ef2133270c0a6d2e2fc873af42abfd8ade078`. 18 OpenJDK loopback TLS scenarios with synthetic CA/leaf, wrong host/CA rejection and exact Java blobs `78f97ea195ea0bcd114702cd469f667c97df01df`, `c6d492bbb10d92c3d38549e041ba6630c802e3d9`, existing PrivateOrigin `14bb90dff6ae57448c08d962a5b9d6c9624c1a28`; fixture generator `4401460e6cf18c6c332de1037e0eca2ab58fe653`. Existing public-only Ed25519 test vector verified by Python cryptography. Swift source/tests parse on Linux Swift 6.2.1 (blobs `7fff76895472ab37fe3a50e7609715ab870a9ea5`, `fd4f2c3f8a9f0a47a173a781835e57b2a8fb4ad1`); CryptoKit not typechecked/executed. Windows verifier candidate and WebView2 navigation changes not compiled; no .NET SDK. Full app API, browser, native, migrations, release package, CI and physical acceptance not executed.

## Native shell verification checkpoint (2026-12-03)

Native Java shell-verification primitive added, not yet invoked by WebView. Reconstructs the ordered protocol-1 identity, validates Ed25519 against independently supplied key and bundle pins, checks every asset and raw worker using bounded streams. 15 actual JVM contracts passed (OpenJDK 21.0.12.1, javac --release 17), including a Python cryptography public-only test vector. Exact source/test blobs c8ac474c877cfee0263d6f287ab6073350583489 / 1c0e96f145df261d036311535246e063bd64f7df. Android platform Signature Ed25519 is documented from API 33; API 26–32 compatible provider still needed. No minSdk increase, fallback to unsigned shell, production pin, native activation, runtime policy or TLS change. Trusted staging, strict JSON envelope decoding, atomic activation, queue-compatible rollback, Apple/Windows verifiers and real device tests remain open.

## Independent web-shell signature checkpoint (2026-12-03)

Added `scripts/sign_web_bundle.py`, a standalone offline Ed25519 signer/verifier using the existing cryptography library. The verifier computes the existing protocol-1 manifest from the candidate static tree without importing candidate Python code; it checks an independently supplied public key, its SHA-256 fingerprint (raw 32-byte Ed25519 public key) and the independently expected bundle ID. Detached signature covers the domain-separated bundle ID and thereby the ordered asset inventory, bytes and worker hash. Bounds and path checks reject redirected assets, malformed inventory, duplicate JSON keys, wrong key/version and modified resources. 12 isolated tests passed (Python 3.13.5, cryptography 46.0.4, pytest 9.0.2); actual project `web_bundle.py` parity tested on synthetic assets. Exact Git blobs `7aa1a05f1668edaf25ce4fe5006e58d485f002d3` (tool), `264cc8801660bc8755567789550617dc0063a0d6` (tests), `266fd963c8041d4c3583aaf36486a1328d60ef6f` (existing server module). Python syntax compilation passed. The pinned project dependency build, real distribution tree, independent trusted native verifier, release signing/key custody, rotation and rollback acceptance are pending. No production keys or signatures generated, no runtime trust changes, CI or deployment. See WEB-SHELL-SIGNING.md.

## P1 packing templates checkpoint (2026-12-03)

Admin-only reusable packing drafts (up to 100 templates, 80 distinct labels per template, 2000 UTF-16 units per material draft); optimistic revision check on edit/delete and explicit copy into event material before saving. Existing event snapshots, packing checks and offline protocol unchanged; no offline admin writes. Additive V15 table, no dependency change. 13 actual isolated FastAPI/SQLite tests (Python 3.13.5, FastAPI 0.128.2, Pydantic 2.13.5, pytest 9.0.2) passed with synthetic authorization/transaction fixtures. Exact tested module/test blobs `3cf9521ea6cbcf25fa929ada0be805a742a985b7` / `8b08b7660841def7b13173e1a0923f7761c7eecf`. Seven Node 22 merge assertions passed on exact production merge excerpt (283 bytes, FNV64 `43fda0da325fba1b`; contract blob `5112e39147f6614e5737073002e46dcad14346d3`). 3 new keys in all 34 dictionaries, existing values preserved; beta translations require human review. Full integrated API case added, not run; UI DOM, actual migration/rollback and device acceptance pending. Dedicated categories/quantities, transfer checklists, multi-child application, stable material IDs and reminder templates remain open.

## iOS cold-start architecture checkpoint

Review of WebKit public documentation and implementation issues confirms that relying on generic arbitrary family HTTPS origins for service workers is not a sufficient supported architecture. A fixed per-build app-bound domain can be considered for private builds, but would not meet the generic distribution requirement. No native entitlement, trust, storage or transport change introduced. Independent local-shell/native API bridge design and real Xcode/device tests remain a separate gate; no CI or deployment.

## Cold-start shell selection recovery checkpoint (2026-12-03)

Fixed persistent 503 after losing the activation marker or selected shell cache. Only a fresh root navigation without an existing window may recover selection; verify complete cached bytes or fetch only the exact pinned manifest/assets over the existing HTTPS origin. Retain any surviving rollback pointer, do not choose waiting caches, do not clear IndexedDB or localStorage, and do not cache a failed selection forever. Node 22.16.0 ran the existing and expanded web-shell contracts successfully with real SHA-256 and cache/network/navigation doubles. Tested blobs: `8441ffe227b806c659c09d8cd3ce1fc0dab95bbe` (worker), `ad2dbf177299290e871aa2b277313078d05002cc` (contract). Complete cache eviction still requires network and the exact bundle; a newer server requires normal service-worker update/activation. Real FetchEvent client identifiers, browser lifecycle, native cold-start, performance and independent signature remain unvalidated. No CI or deployment.

## Weekday and reminder editorial checkpoint (2026-12-03)

Reviewed ten labels in each of the 30 beta dictionaries (300 total; 266 corrected): seven ordered weekday abbreviations, departure, next departure and relative snooze. Four baseline dictionaries, sensitive fallback policy and other labels unchanged. Connector V8 checks parsed before/after JSON, verified key sets, non-target values, seven distinct weekdays and `{minutes}` retention in each modified dictionary. Regression test added; full pytest, browser, native and human review remain pending. Web-shell identity is calculated from resource bytes on startup, so the existing asset inventory requires no change. No CI or deployment.

## Locale recovery and beta editorial checkpoint

390 everyday translations examined, 360 corrected across 30 beta dictionaries; 34 active languages retained. Structural checks across 27,540 effective entries including English fallback values, connector-based; isolated production-fragment JavaScript runtime contract passed. Extended Python inventory and regression tests added; integrated suite and native-speaker review/device layout pending.

## Android private trust pre-build verification checkpoint

Exact generated policy, two-resource inventory, external paths, public CA hash and explicit Gradle preflight; 27 real Python tests passed. Gradle/SDK and device validation pending. Dynamic private CA enrollment remains an architectural gate.

## Runtime shell integrity checkpoint

Actual Node shell contract passed with real SHA-256 and simulated cache/network/worker lifecycle. Exact repair, runtime corruption, version mismatch and existing-cache reinstall preservation. Real client cold start and performance pending.

## iOS local snooze checkpoint

Bounded one-shot repeat, unique notification identity, shortened-window cancellation, orphan cleanup and foreground checks. Actual Foundation Swift contracts passed (19 new assertions); no Xcode/physical test.

## Android local snooze checkpoint

Single bounded local departure repeat, token-bound notification action and no server write. 22 actual SDK-free Java assertions passed; Android Gradle/JUnit and physical notification/permission/lifecycle tests pending.

## Native renderer recovery checkpoint

Android renderer teardown/retry, iOS typed failure diagnostics and stale delegate guards, Windows WebView2 process failure handling. Actual Foundation Swift contracts passed; native UI builds and crash tests not executed. No CI/deployment.

## Windows installer path hardening

29 synthetic Python preflight tests passed; reserved names, case collisions, mixed roles, journals and ancestor links refused. Additional install/uninstall reparse guard is source-only; Windows compiler/runtime acceptance pending.

## Windows independent installer recipe checkpoint

Separate per-user Inno Setup recipes, fixed program paths, conservative uninstall and isolated publish validator. 16 real Python tests passed on Linux with synthetic PE headers. Windows/ISCC builds and real install/uninstall/rollback/signing not run; see INSTALL-WINDOWS.md.

## Native summary expiration checkpoint

Timezone-aware day boundary, offline cap, Android/iOS summary expiry and resume/timeline checks. V8 contracts, 16 Java pure-model assertions and actual Swift Foundation contract passed. SDK builds and physical alarms/widgets/cold-start acceptance pending.

## Host discovery checkpoint

Shared endpoint validation and opt-in host publisher CLI for compatible Linux/NAS/Pi hosts. 18 actual Python tests with publisher/interface doubles passed; physical discovery, host dependencies and installer acceptance pending.

## Android private trust checkpoint

Optional fingerprint-verified public CA overlay with exact local DNS domain scope, default system trust, separate TLS error diagnostics. 15 actual Python certificate/overlay tests passed; Android build and device validation not run. No generic in-app private CA enrollment yet.

## Offline daily presentation checkpoint

Persistent local focus/countdown/appearance, minimized account appearance snapshot, no administrative or preference replay, offline navigation guard. JS contracts with doubles passed; one API regression added, not run. No CI/deployment.

## Replay compatibility checkpoint

Safe-v1 status/window marker and dedicated replay route, shared legacy receipts, partial-payload detection, revision-guarded snapshot replacement. 22 isolated HMAC/Python tests and persistent JS contracts with doubles passed. Two new integrated API cases and a packing regression assertion await execution. No CI/deployment.

## Offline conflict review checkpoint

Individual signed/legacy conflict review, capability quarantine, expired-window recovery counts, local-clear confirmation, four primary locales plus English fallback. Persistent JS contracts passed with storage/HTTP doubles; real browser, native confirmation and rollback acceptance pending.

## Offline rotation undo checkpoint

Shared materialization/undo participant selection and rotation fallback, v10 current-day rotation undo. Eight isolated SQLite/rotation tests passed with context doubles; two API cases and a rotation regression added, not run. No schema change, CI or deployment.

## Offline custody and reward projection checkpoint

Continuous custody groups, local completion/undo projection, provisional reward baseline and pending personal progress, signed request eligibility, reward-last replay. Eight isolated Python tests (real reward SQL, custody preview double) and persistent JS contracts passed. Two new API cases and strengthened existing assertions await execution. No CI/deployment.

## Offline personal-task completion checkpoint

Version-11 combined creation/completion, scoped planning refresh and savepoint rollback; legacy payload detection, queue toggling and immutable retries. Nine isolated SQLite tests and JS contracts passed with doubles; two API regression tests added, not run. See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md). No CI/deployment.

## Current-day offline undo checkpoint

Implemented version-10 signed undo, V15 additive occurrence revision nonce, current policy/owner/date verification, checklist preservation, custody refresh and immutable queued undo. Ten isolated SQLite cases and persistent JS contracts with doubles passed. Three API tests added, not run; see [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md). No CI or deployment.

## Readiness and legacy-cache recovery checkpoint

Signed child preparation/departure confirmations, explicit readiness revision invalidation, read-only legacy recovery, receipt validation and consolidated forecast caching implemented. Six isolated SQLite tests passed; V8 state-transition simulations passed. See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md) for precise evidence and remaining limits. No CI or deployment.

## Cross-device discovery checkpoint

Opt-in Windows announcement and Android/iOS/Windows search are implemented in source. 22 isolated Python tests, 8 Java and 7 Swift address assertions passed; actual multicast, native builds, private CA enrollment and NAS publisher pending. Windows-only LGPL dependency adds a binary license gate. See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md) and [LOCAL-HTTPS.md](LOCAL-HTTPS.md). CI remains manual and unused.

## Local HTTPS / onboarding checkpoint

Local certificate generation, explicit public certificate export, same-PC server suggestion, verified initial client association and explicit certificate replacement have been developed. See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md) and [LOCAL-HTTPS.md](LOCAL-HTTPS.md) for precise evidence and limitations. 27 isolated Python tests and Java/Swift origin contracts passed; native builds and actual device trust/discovery remain pending. No CI or deployment.

## Deferred daily actions — P0 continuation

Personal tasks, reward requests, signed custody-period completions, and cross-tab/peer reconciliation have been extended. See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md) for precise commit references, isolated test evidence, the corrected intermediate substitution defect and outstanding acceptance gates. No CI or deployment.

## Priority 1 development checkpoint

Six focused implementation commits and this follow-up are recorded in [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md), with exact local-test evidence and unresolved P0 gates. No CI or native build was run. No deployment or publication.

## RC1 remaining work and localization / presentation review — 2026-12-02

See [RC1-REMAINING-WORK.md](RC1-REMAINING-WORK.md) for prioritized remaining development, the confirmed French default-routine defect in current source, and bilingual screenshot acceptance criteria. Owner wants genuine English/French presentation and another localization pass. Preserve existing school-calendar date snapshots (no original PDF). This entry records a source review and backlog only; no runtime fixes or screenshot capture performed. CI remains paused.

> **Evidence scope:** results from earlier internal development stages are historical and were not transferred with the Git history. They do not establish validation of the current RC1 commit. CI remains paused pending owner approval.

Owner decision: application hosting is local only. Remove Fly.io deployment assets and privileged image target, retain native ARM64 installation acceptance and optional Internet integrations. No deployment, no change to repository visibility, no CI execution. Historical test results below describe their exact commits, not the current hosting scope.

Owner requested no CI until final acceptance. Seven RC1 workflows now manual (0626805). New development commits through 2fa8e4e add parent snapshots, self-pairing, per-device sync request/receipt, integrity-checked web shell, offline equipment and cached rewards, refresh after administrative mutations. See [OFFLINE-FIRST-WINDOWS.md](OFFLINE-FIRST-WINDOWS.md) for precise limitations and isolated checks. Full tests and platform compilation NOT rerun; baseline ad770aa green. No publish, deployment or tag change.

Owner clarification: admin changes require online authenticated server; no persisted drafts or admin replay. Commit b013f15 adds common UI save gating, live authenticated probe, write preflight and browser regression coverage. Parent cold-start offline consultation remains pending. Earlier Windows prototype build and frozen backend HTTPS smoke passed (historical evidence, not transferred); all four baseline workflows on d97d94c green. New CI pending; no deployment or release replacement.

## RC1 — offline-first et Windows (2 décembre 2026)

Owner approved the architecture in [OFFLINE-FIRST-WINDOWS.md](OFFLINE-FIRST-WINDOWS.md). Commits d411fc0 and a79322b added a bounded 30-day child planning/replay API and IndexedDB client; initial SQL quoting regression fixed at 87cbbdf. All four workflows green for 87cbbdf: functional (historical evidence, not transferred), security (historical evidence, not transferred), iOS (historical evidence, not transferred), ARM64/Fly (historical evidence, not transferred). Windows prototypes added at 6d607bb; Windows build CI (historical evidence, not transferred) pending at the time of writing. Remaining: full parent/child offline CRUD, secure LAN setup, first-parent QR, native persistent offline cold start, server sync requests and signed web update protocol, physical tests. No publication or deployment.

Owner clarification (2026-12-02): the request to remove beta languages concerns only the eight quarantined packs (is, ga, be, hy, ka, az, cy, gd), not all 38. Restore the other 30 exactly from the previous source; 34 active languages in RC1. Preserve the existing safety tests, fallback policy and user history. Only preferences for the eight retired languages fall back to English. Schema V15 and original release assets unchanged; exact-commit CI required.

Documentation follow-up (2026-12-02): both READMEs enumerate the 42 implemented language choices from `kidontrack/static/locales/manifest.json` (4 primary, 30 beta, 8 beta with extensive English fallback). Roadmap and specification now target RC1; historical references and the inactive RC2 branch are preserved. No runtime, release tag or published artifact changes.


Owner directed that all further work, including approved child/checklist artwork, PWA/native icons, Raspberry Pi and Fly.io guides and packaging, belongs to RC1 until explicitly authorized to start RC2. The RC1 continuation retains version 0.9.0-rc1 and schema V15. Source assets and hosted build/acceptance preparation are brought over without modifying the existing RC2 branch. The originally published tag 8dd644c and downloadable AMD64 archive remain unchanged. Exact-commit CI, physical Pi and real Fly deployment remain pending; no external resources created.

# RC1 — presentation and ready-made installation kit

Validation complete: private workflow 46854979015 (historical evidence, not transferred) verified the tagged RC1 artifact, all new relative documentation links, thirteen authentic screenshots, archive checksums, first-time interactive installer in an extracted kit, overwrite refusal, administrator creation, RC1 health endpoint and 256 MiB container limit. The earlier test-run error reading the intentionally root-owned configuration was corrected without weakening file permissions. The private release now includes `KidOnTrack-v0.9RC1-install-amd64.zip` (83,969,529 bytes; SHA256 a281cb978d57d2f696d392ff661d0686bdf4e85c89263b19af16137e88a27e01) and its checksum. Physical NAS/HTTPS setup remains an operator task. The temporary write-enabled packaging workflow was removed after the successful run.

Owner requested a bilingual parent-oriented home, feature gallery and separated technical docs. Documentation/packaging-only follow-up: RC1 tag and runtime stay at 8dd644c. The kit repackages the exact validated AMD64 image, keeps private HTTPS and one-worker compose defaults, and provides a fresh-install helper. No public registry, NAS access, native SPK/QPKG or physical compatibility claim. See INSTALL.md and packaging/rc1. RC2 remains separate and inactive.

# v0.9RC1 — release candidate packaging

At initial packaging, the owner approved integrating the latest verified candidate into main and creating RC2 separately; the subsequent instruction supersedes that development direction. Baseline 74e790b: all four workflows green, 199 Python tests, 341 explicit Chromium interactions, 31,752 structural locale entries (zero errors), V5/V14 rollback, hosted AMD64 container, Android debug and iOS simulator. RC1 packaging sets release metadata, app label and cache version; no schema or behavior changes intended. See RELEASE-RC1.md and INSTALL-RC1.md. No physical deployment or public distribution.

# Campagne finale — nettoyage des exports et audit météo

Protection des exports SQLite par répertoire temporaire privé; suppression du fichier et des journaux SQLite en cas d'échec de copie ou d'anonymisation et après transfert réussi. Tests injectant deux erreurs et vérifiant le succès. Extension de l'inventaire linguistique aux 29 libellés météo effectifs par langue (38 bêta en repli anglais explicite). Aucune validation physique. CI à vérifier.

# Campagne finale — ressources natives et preuves

304 libellés natifs courants relus (8 × 38), maintien du repli anglais pour prompts sensibles. Inventaire structurel complet web/catalogue/Android/iOS des 42 langues avec JSON par langue, et archive source Git exacte SHA256 dans la CI privée. Contrôles en cours; pas de publication.

# Campagne finale — agenda par foyer

Filtre foyer ajouté à l'agenda et à l'export ICS (événements communs conservés, droits/foyer validés côté serveur); modification du nom et de la couleur du foyer avec ID inchangé. Tests API et Chromium ajoutés, CI à confirmer. Pas d'archivage de foyer destructif; superposition multi-enfants et historique complet restent partiels.

# Campagne finale — acceptation du cahier des charges

Matrice détaillée des 20 scénarios §10 et des exigences transversales dans FINAL-RC-COVERAGE.md. Ajout de scénarios composés A01/A02/A03/A05, familles synthétiques 1/2/5/10 enfants et vérification de l'isolation. CI à confirmer. Les fonctions partielles sont distinguées des validations physiques; aucun déploiement.

# Campagne finale — catalogue enfant

Relecture de 608 libellés quotidiens (16 × 38) et mise en repli des autres libellés automatiques du catalogue, dont les erreurs concrètes étaient importantes. Les modèles personnalisés, historiques, identifiants et 4 langues principales restent intacts. Tests et cache versionné; CI à vérifier. Les 42 langues restent disponibles, relecture native nécessaire.

# Campagne finale — troisième passe linguistique

646 entrées ciblées (17 × 38), libellés quotidiens, récompenses et push. Repli anglais pour les explications sensibles qui perdaient leur sens, contrôle des répétitions dans tous les packs bêta. Les 42 langues restent disponibles, sans promotion de statut. Tests et invalidation cache ajoutés; CI à confirmer. Voir EUROPEAN-LOCALIZATION.md.

# Campagne finale — optimisation SQL (schéma 15)

Baseline e834a6d intégralement verte : 180 tests Python, rollbacks V5/V14, 339 interactions Chromium, sécurité, Docker, Android et iOS simulateur. Optimisation agenda : packing_checks groupé par bloc de 32 jours par série, pas de requête sans matériel; maintien des valeurs d'occurrence, y compris exceptions non triées. Tick push sans transaction d'écriture si aucune inscription ni récupération à faire. Tests SQL instrumentés, CI à confirmer. Aucune modification du schéma ni accès physique.

# Reprise — présentation native iOS

La CI du commit visuel 7fb5afd a réussi intégralement. Capture réelle du simulateur iOS 46843086317 examinée : application lancée, écran d'association rudimentaire avec letterboxing. Ajout de métadonnées de lancement générées et d'une présentation SwiftUI responsive, couleurs système et marque locale, clavier/submit natifs et contrôle du plist compilé. CI macOS et captures à vérifier; aucune signature de distribution ni installation physique.

# Reprise — import ICS général

Commit météo 79fa997 : CI fonctionnelle, sécurité et iOS entièrement réussies (157 tests, V5/V14 rollback, 339 interactions). Relecture de l'import général ICS : enveloppe et imbrication strictes, alarmes et métadonnées VTIMEZONE ignorées sans écraser les champs, refus des doublons, règles et dates non représentables, exclusion dans le fuseau de l'événement. Nouveaux tests de régression, CI à confirmer. Les calendriers complexes non représentables doivent être développés/exportés en occurrences à la source.

# Reprise — revue visuelle et Bandit faible

iOS commit 3d8a9d2: run 46843086317 (historical evidence, not transferred) passed Swift contracts, unsigned app/widget build, metadata, simulator install and live launch/screenshot. Inspected eight actual browser screenshots from f6cf6d7; fixed observed mobile navigation/departure layout, desktop header, weather placement and focus loss during refresh. New Chromium assertions; see UI-VISUAL-REVIEW.md. Inspected all four low Bandit findings from artifact 46843086460; documented two OAuth public endpoints and two intentional fixed PDF subprocess findings, no suppression. Current CI pending; physical gates remain open.

# Reprise — météo, validation fournisseur et icônes

CI Codex f6cf6d7 confirmée : 154 tests, rollbacks V5 et V14, 86 langues/rôles, 202 navigations, 37 sections, 339 clics. Nouvelle tranche : désactivation météo évite le calcul de garde; distinction des homonymes, déduplication et contrôle du format géocodage; contrôle de l'horodatage réel et codes WMO; icônes SVG originales accessibles, cache PWA invalidé. Tests synthétiques ajoutés; CI à vérifier. Pas d'appel réel au fournisseur ni déploiement.

# Reprise de la campagne finale — iOS

Codex a livré 5ac5d41 et f6cf6d7. CI fonctionnelle 46842401427 et sécurité 46842401536 réussies. CI iOS 46842401492 : contrats Swift et compilation application/widget réussis, installation refusée par CoreSimulator (CFBundleName absent dans le plist du widget). Correction du plist et contrôle des métadonnées des produits compilés avant installation. Relance CI nécessaire; aucune signature de distribution, validation physique ou fusion.

# Campagne finale sur la RC 0.9.0

Branche `campaign/final-rc-quality`, issue de la tête de la PR #2 `e817f7d`. Données de test synthétiques. Le schéma reste en V15.

| Jalon | Résultat reproduit |
|---|---|
| Diagnostic des migrations | Sur la base exacte, les deux tests annoncés s’arrêtent sur `15 == 14`. La migration crée les tables météo, désactivées par défaut. Les assertions portent maintenant sur V15, les deux tables vides et les invariants historiques existants. Trois régressions ciblées réussies. |
| Retour arrière | Les programmes V5 (`4366963`) et V14 (`cae6417`) créent chacun une base et sa sauvegarde. La RC migre deux fois, restaure, conserve les identifiants, les validations et le matériel. L’ancien programme refuse V15 et rouvre la sauvegarde pré-migration dans un répertoire indépendant. Les deux parcours ont réussi localement et sont exécutés en CI. |

# Current continuation — optional home weather (schema 15)

Baseline cae6417: functional CI 46827425198 and security CI 46827424960 both succeeded; Bandit medium/high zero. This tranche adds optional Open-Meteo household weather, town search, custody selection, bounded cache and compact child UI. New schema 15; exact old V5 rollback test updated and V14 migration fixture added. Provider calls mocked in tests, no real family data. See WEATHER.md. Current CI must confirm separately. No deployment.

---

# Current continuation — Bandit triage (schema 14)

Baseline 626bbba: functional CI 46826214434 green; security run 46826214458 pip-audit/npm audit passed, Bandit failed with six B608 and two B314 medium findings (zero high). All eight addressed with literal SQL, closed option stores and explicit defusedxml parsing; no suppressions. Added regression tests. Current CI pending separate confirmation. See [security audit](SECURITY-PERFORMANCE-AUDIT.md).

---

# Current continuation — second localization review (schema 14)

Security/performance commit 7d60b44: CI 46825346660 (historical evidence, not transferred) passed all three jobs, 124 Python tests and full Chromium audit (86 locale checks, 200 route clicks, 37 section clicks, 333 explicit clicks). This tranche reviews 22 navigation/action keys in each of 38 draft web languages (836 entries); one structural fallback, explicit English beta marker, placeholder/control regressions and cache refresh. No promotion to native-speaker-reviewed status. Latest CI remains separate. No migration or deployment.

---

# Current continuation — security and SQL audit (schema 14)

At 873b8da, CI 46783256297 passed Python (113), Docker, Android and prior Chromium suites; new browser audit reached its timer sound assertion but failed. This tranche fixes virtual clock setup, hardens XML/ZIP and request validation, bounds simultaneous imports, optimizes repeated agenda SQL and ordinary-task event scans, and protects display of known corrupt historical catalog labels. Added focused security and query-count tests; current CI remains separate. No migration or deployment.

---

# Current continuation — functional and browser audit (schema 14)

Strict all-day ICS parsing rejects duplicate dates, invalid calendar envelopes, unsupported recurring/timed components and reversed intervals without partial import. Published-copy provenance cannot be forged via preview/apply. Restarting the timer cancels the previous timeout loop; finish sound plays once. New deterministic exotic-date, recurrence, race, source and browser acceptance suites. Browser audit covers all 42 locale selectors for both roles, all top-level routes/tool tabs, numerous actual form actions and state assertions; inventory of controls and clicks is retained as a CI artifact. External provider discovery is mocked; no production data. Current CI and coverage report must be checked before declaring success. Full physical-device and NAS acceptance remain pending.

---

# Current continuation — linguistic safety hardening (schema 14)

The preceding FWB commit 0cc9fc4 passed all three hosted CI jobs (historical evidence, not transferred). Targeted semantic review found severe machine-draft contamination; 380 high-impact UI translations revised, eight bundles quarantined with explicit English fallback, native critical prompts and remaining unreviewed sensitive UI messages use English, generator/reapplication guards and regression tests added. See [localization safety review](EUROPEAN-LOCALIZATION.md). New CI results must be checked separately. No production deployment.

---

# Current continuation — supplied FWB calendar data (schema 14 unchanged)

The previous head f2f878f passed all three hosted CI jobs and installed 42 planned locale packs. The supplied FWB PDF dates are now a distinct offline snapshot (32 intervals), with a Mardi Gras ICS parser regression fix. See [source reconciliation](MANUAL-SCHOOL-HOLIDAYS.md) and [browser acceptance](CHROMIUM-ACCEPTANCE.md). Current CI and real-browser acceptance of this new change must be checked separately. No production deployment.

---

# Current continuation — schema 14

Draft PR #2 (`review/codex-pr1-hardening`), not main. Manual school holiday and published Flemish snapshot functionality added. Commit d47ae90 passed full hosted CI (historical evidence, not transferred): 85 Python tests, V5→V14→V5 rollback, existing Chromium smoke and full suite, AMD64 container and Android build. European localization is a separate tranche: inspect the manifest for actually installed languages and the current commit's CI, not this earlier checkpoint. New packs are machine drafts, with explicit English fallback for rejected translations. Translation generation (historical evidence, not transferred). [Browser acceptance handoff](CHROMIUM-ACCEPTANCE.md). No production access or deployment.

---

# Current continuation — schema 13

Eight additional development tracks are in PR #2. See [RC-8-MODULES.md](RC-8-MODULES.md) for functionality, verified CI and gates. Historical sections below describe older commits, not the current schema.

---

# Current continuation — schema 10

See [RC-CONTINUATION.md](RC-CONTINUATION.md) for verified commits, tests, acceptance limitations and migration decisions. The latest validated functional commit 13abef1 passed 66 Python tests and all three CI jobs. Commit df706fc adds rollback and load controls, whose results are separate. The older journal below describes historical stages.

---

# Point de reprise — consolidation Codex / dev2

La branche de référence pour la prochaine campagne est `review/codex-pr1-hardening`. Voir [la matrice de consolidation](CONSOLIDATION-DEV2-CODEX.md) pour les choix, les preuves CI et les blocages. La tranche 905063e a réussi 52 tests Python et tous les jobs GitHub Actions. Le commit 8f107d2 introduit le schéma SQLite V7, dont la CI est en cours au moment de ce relevé. La PR #1 et le WIP d'édition d'occurrences restent intacts. Les mentions de schéma V5 ci-dessous décrivent l'état historique de la PR #1, pas cette branche.

---

# KidOnTrack 0.9.0 — journal du candidat

Branche de travail `release/0.9.0-rc`, issue du commit intégré `f90d70a` de `main`. Les travaux de validation 0.1.2 restent dans le stash local du même dépôt. Les écarts de référence sont décrits dans le [handoff 0.9](V0.9-DEVELOPMENT-HANDOFF.md).

## 2 décembre 2026 — validation Cloud

| Tranche | Preuve obtenue | État |
|## Point d'arrêt demandé et validations restantes

| Exigences | Résultats de la branche | Suite proposée |
|---|---|---|
| A01–A07, A09, A13–A15 · garde, agenda et trajets | Aperçu non destructif sur trois mois, conflits et trous, ancres de préparation et de départ indépendantes, grilles mois/année, édition coparent sur autorisation explicite, réévaluation des tâches et routines temporaires. | Tester un lundi de transfert avec un changement d'heure, deux enfants et calendriers A/B distincts. Terminer l'édition d'une occurrence et la reconstruction de l'historique, les tâches uniques par période de garde et les voyages multi-fuseaux. |
| A10 · migration et restauration | Fixture du schéma v1, contrôle d'intégrité et restauration sur copie avant remplacement. Les sessions, abonnements et jetons d'intégration sont invalidés. | Exécuter les chemins v2–v5 sur copies synthétiques et effectuer un vrai aller-retour avec l'ancien binaire. |
| A11–A12 · calendriers scolaires | Fenêtre glissante, découverte de groupes, cache partagé et conservation de la dernière donnée valide. OpenHolidays a retourné des périodes pour BE-FR et BE-NL sur 2026–2028. Pour BE-DE, aucune période exploitable n'a été obtenue sur cette fenêtre. | Tester les adaptateurs officiels et le repli ICS manuel. Vérifier une révision de source pendant une garde de vacances, puis contrôler la deuxième année publiée. |
| A08, A18 · notifications et appareils | Chiffrement Web Push réel et transport simulé, préférences par appareil, délai et purge à la révocation. | Envoyer des push sur Android et iOS avec consentement. Vérifier plusieurs appareils, mode silencieux, redémarrage, expiration et absence de doublons. |
| A16–A20 · langues, OCR et utilisation hors ligne | Chromium en FR/NL/EN/DE. OCR local d'une image et d'un PDF scanné, import ICS COUNT/EXDATE et cellules numériques XLSX, confirmation humaine. Agenda et matériel disponibles hors ligne, validations réconciliées et purge après révocation. | Essayer des scans de faible qualité et des grilles complexes, vérifier les modèles OCR FR/NL/DE et faire relire les traductions. Tester le mode avion, deux appareils concurrents et une révocation pendant une coupure. |
| Android et iOS · validation externe | APK de débogage signé, quatre tests JVM, lint sans erreur, installation et démarrage sur émulateur Android 15. Le widget a été enregistré. Sources et métadonnées iOS vérifiées sous Linux. | Android réel pour association, hors-ligne, affichage du widget, redémarrage et rappels. macOS/Xcode pour compilation iOS, App Group, signature et essais sur appareils. |
| Conteneur et distribution | Build Linux amd64 intermédiaire avec dépendances épinglées et assets OCR locaux. Audits PyPI/npm sans avis connu après correction de pytest. | Refaire le build sur le SHA de la PR, mesurer RAM et CPU au repos et en charge avec la limite 256 Mio, puis vérifier le DS1513+ séparément. Évaluer les webhooks, l'audit final et la preuve de rollback avant tout déploiement. |

L'édition d'occurrences et la proposition de schéma 6 ont été isolées avant la PR. Le schéma de cette branche reste en version 5. Les validations GitHub Actions du SHA de la PR et sur matériel réel restent à réaliser.

---|---|---|
| Baseline intégrée | 29 tests et smoke Chromium réussis dans le Cloud. L'installation binaire exclusive échouait sur `http-ece`. La CI et l'image acceptent le seul sdist Python requis. | CI hébergée sur le SHA corrigé à confirmer |
| Conteneur et OCR | Premier build amd64 avec dépendances épinglées, bundle CA privé au build et OCR local. Le build final et les mesures sont enregistrés séparément. | Build intermédiaire vérifié |
| Sécurité et migrations | Restauration préparée sur copie, refus de sauvegarde invalide sans modification de la base active, authentification et révocation, protection des réponses de validation. | Tests de régression locaux |
| Planification et rappels | ICS COUNT/EXDATE, réévaluation des tâches liées aux événements, historique des sous-tâches, fraîcheur du cache scolaire. Chiffrement Web Push réel contrôlé avec un transport local simulé. | Livraison physique en attente |
| Navigateur | Chromium réel, parent et enfant en FR/NL/EN/DE, agenda et matériel hors ligne, réconciliation des validations et révocation. OCR local d'une image synthétique sans requête tierce. | Vérifié en Cloud |
| Mobile | Android et iOS suivis dans [la documentation mobile](../mobile/README.md). | Essais physiques et signature de distribution en attente |

Les contrôles utilisent les fixtures du dépôt, des comptes synthétiques et les endpoints publics de fournisseur lorsqu'ils sont explicitement testés. Les résultats hébergés antérieurs référencent le commit intégré. Run GitHub Actions 46755757155 (historical evidence, not transferred)

---

# État de développement — point de reprise

- Code fourni : V0.1.2, non confirmé sur NAS. V0.1.1 API validée sur NAS par l'utilisateur; la mesure CPU/RAM est ponctuelle.
- Suite V0.1.2 : 14 tests avaient été déclarés réussis dans l'environnement de génération (versions locales différentes des versions NAS); browser smoke bloqué par Chromium. Dépendances exactes, CI et conteneur V0.1.2 restent à valider. Tailscale 1.58.2 déconnecté à la dernière observation; aucun changement réseau autorisé.
- Le cahier des charges détaillé est `SPECIFICATION.md`. Les ajouts V0.1.2 et demandes ultérieures sont précisés dans `README.md`, `AGENTS.md` et `ROADMAP.md`.
- Première tâche : établir un état de référence reproductible, vérifier la CI, créer une matrice exigence -> test -> résultat et une branche de développement. Ne pas considérer les modules futurs comme réalisés.

## Vérification locale du kit

- 14/14 tests API réussis (Python 3.13.5, FastAPI 0.128.2, Uvicorn 0.48.0, HTTPX 0.28.1; ce ne sont pas les versions exactes NAS). Fixtures anonymisées. Syntaxe JS, Bash et parsing YAML réussis. CI GitHub, Chromium, image et NAS non exécutés pour ce kit.

## Journal à compléter par l'agent à chaque tranche

| Jalon / exigence | Statut (todo, in progress, verified, blocked, manual pending) | Test / commande / résultat | Commit | Limite / prochaine action |
|---|---|---|---|---|
| Baseline 0.1.2 | todo | Rejouer suite, browser, image | — | CI initiale à exécuter |
| 0.2.0–0.9.0 | todo | Voir ROADMAP et SPECIFICATION | — | Décomposer en critères testables |
| NAS ancien / appareils réels / signatures / publication | manual pending | Aucune validation nouvelle | — | Action humaine ultérieure |

## Independent alpha snapshot

This worktree is `0.9.0a1`, not full 0.9.0. See `PARALLEL_ALPHA.md` for the executed tests, requirements matrix and blockers. Do not infer completion of a milestone from the version string. No production deployment. Review separately from active Codex Cloud branch.

Owner approved AGPL-3.0-only. Current source documentation is sanitized for private host/service identifiers. Historical Git objects, old releases, workflow logs and PR revisions are not sanitized by a normal commit; publication remains blocked pending full secret/content audit and clean public export.

Publication preflight: root AGPL-3.0-only license and third-party notice inventory added, future container/Windows/ARM64 packages include notices. Current source and documentation have been sanitized for known private infrastructure identifiers. Targeted review of 125 text files for known identifiers, known non-noreply commit emails and common secret formats did not reveal a matching secret format. This is not Gitleaks and not an exhaustive historical/binary audit. Three obsolete open pull requests were closed without merging. Branch and release deletion, historical author-email removal and discussion archiving are not supported by the available connector. `scripts/audit-publication.sh` provides a local Gitleaks history and tree check; no Gitleaks result yet. Keep the original repository private. Prefer a reviewed, newly initialized public source snapshot rather than publishing historical private metadata. CI remains manual.
