# Windows RC1 — independent installer development recipes

## Native backup export candidate

In the independently signed Windows client, an authenticated full parent may initiate online backup export and choose a protected local NTFS destination. The candidate streams to disk instead of building a JavaScript Blob, checks SQLite header/length, rechecks the same live identity before publication, and never overwrites an existing destination file. The destination is created exclusively with a protected Windows ACL and delete-on-close armed, then renamed by handle after final authorization; publication clears that disposition on the same handle. Unsupported filesystems, network shares and redirected paths fail closed rather than falling back to an unprotected plaintext file. Exported SQLite data is not encrypted: use protected storage and restrict access. An incomplete .partial file from an earlier build must never be restored; do not bulk-delete files in user-selected folders. On Windows, test real NTFS ACL, process termination after flush/rename, cancellation, disk space, publication, revocation and restoration on a synthetic test profile. The native code and Windows-specific console contracts have not yet been compiled or run with the Windows SDK; the browser path remains separate.

## Roles and prerequisites

- Server: tray application and one-worker local backend, install to the current user's LocalAppData\Programs\KidOnTrack\Server. Family database, TLS keys/configuration and other server state remain in LocalAppData\KidOnTrack\Server.
- Client: WebView2 application and independent discovery helper, install to LocalAppData\Programs\KidOnTrack\Client. The associated origin and WebView profile (including pending offline operations) remain in LocalAppData\KidOnTrack\Client.
- Native x64 Windows 10 build 19045 or newer is the source installer's conservative floor; actual supported Windows versions still require tests. Windows Client needs an already installed, supported WebView2 runtime. No automatic runtime download. Do not run these per-user installers as another user or deliberately elevate them.
- Use an independently verified, licensed Inno Setup compiler supporting x64os (6.3 or later). It is not distributed by this repository or downloaded by the build helper. Review its applicable terms and the redistributable installer engine before releasing any executable. Official directive reference: https://jrsoftware.org/ishelp/.

## Build on an isolated Windows machine

Prepare fresh separate publish trees using the packaging steps in the existing manual Windows development build recipe (see .github/workflows/windows-rc1.yml). The public standard-runner development CI is authorized; the authorized operator may also perform the steps locally. Run `python scripts/stage-windows-notices.py out/server` and the corresponding command for `out/client` after publish, using the exact installed dependency environment. Each publish tree must contain its expected executable/companion and the current LICENSE, THIRD-PARTY-NOTICES.md and `licenses/` directory, copied from the exact checkout. Do not include real profiles, certificates, logs, database backups or generated private Android resources.

From the exact RC1 checkout, validate without compiling:

    python -m windows.installer_build

Then explicitly choose a trusted installed compiler (replace the example path with its verified actual path):

    python -m windows.installer_build --compiler "C:\Tools\Inno Setup 6\ISCC.exe"

Use --role server or --role client to build just one. Keep the staging trees unchanged during validation and compilation. Never bypass a refusal without inspecting the cause. The preflight checks PE machine headers, known profile names/extensions, exact license notices, role mixing and reparse points; it is not a complete binary/secret/license audit. Output is expected under out/installers with distinct names ending in x64-unsigned.exe. No automatic launch, publication or signing. Verify outputs and record exact tool and source versions, hashes, dependency provenance and source availability. Do not distribute unsigned development installers.

## Install, upgrade and uninstall acceptance

1. Install each role separately in a clean VM, verify separate Start menu shortcuts and uninstall entries, no elevation requested, no automatic launch or autostart, and no new service, firewall/router rule or certificate-store entry. Open the desired application manually. Follow LOCAL-HTTPS.md for first setup and trust.
2. Before upgrade or removal, synchronize pending child operations where possible. Record unsynchronized operation IDs in a protected synthetic acceptance fixture. Close the Client and explicitly stop/exit the Server tray and verify its backend/discovery processes have ended. Disable the optional server autostart if desired. Back up the database using the version's supported SQLite backup procedure (see INSTALL-RC1.md); keep configuration, certificate/key and profile backups private and protected. Never copy a live SQLite database as a substitute for a consistent backup.
3. Use the existing role's Windows uninstall entry. Uninstall removes installer-owned binaries/shortcuts and only the server autostart value that exactly matches the installed server's quoted executable path. It intentionally retains both roles' data profiles and trust. A portable build's startup value must not be deleted. No broad directory deletion. If a program directory remains, inspect it; remove only an empty program directory, never a data profile.
4. Install the new package. The fixed program path and refusal of existing directories deliberately require a clean binary reinstall instead of an in-place merge. Verify existing profiles reopen, exact offline operations persist, and normal TLS verification remains enabled. Test interrupted installation/uninstall with synthetic data. Do not use this as a database downgrade mechanism; rollback requires the matching old binaries and a compatible pre-upgrade backup as described in INSTALL-RC1.md.
5. For deliberate client data removal, use its existing Forget this server flow only after synchronizing or explicitly accepting loss of queued work. Uninstall by itself is not a privacy wipe. A server profile removal is a separate owner-controlled data-destruction decision, not an installer option.

Record Windows version, exact commit and compiler versions, actual x64 payload checks, installer/uninstaller hashes, screenshots in EN/FR/NL/DE, coexistence, startup behavior, denied unsafe paths, busy-app refusal, retained profiles, interrupted upgrade, offline cold start, signature validation and source/license audit. All of these remain pending until run. No CI, production deployment or publication without owner approval.

## Signed-shell client build

Release client builds require a dedicated verified `kot-shell` export and independently authenticated release pins (raw Ed25519 public key, its SHA-256 fingerprint and exact bundle ID). Supply `-p:KotShellAssets=...`, `-p:KotShellKeyHex=...`, `-p:KotShellKeySha256=...` and `-p:KotShellBundleId=...` to `dotnet publish`. The manual CI recipe uses an ephemeral development key only. The public package is included under `out/client/kot-shell`; the verifier is now a runtime dependency. Verify the signed client distribution itself before installation. Existing legacy profiles are refused, not erased or implicitly migrated. Do not clear queued operations to make acceptance pass. Clean signed profiles, upgrades between compatible signed builds and the legacy migration gate must be tested separately.

### Cache-only Windows profile transition

The signed Windows client now verifies the bundled shell first, opens an initially blank WebView2 on the same existing profile, clears only ServiceWorkers, CacheStorage and DiskCache, then atomically writes the signed-profile marker and attaches verified routing before navigation. It does not clear cookies, IndexedDB or LocalStorage. If cleanup or marker commit fails, the client refuses navigation; the next signed launch retries. An interrupted explicit legacy purge remains blocked. Test real profile/session, all pending operation IDs and worker removal on a synthetic VM before accepting this migration. Existing Web Push registrations are removed by this transition; verify native notification requirements separately. No legacy network-only downgrade after completion.

The RC1 Windows workflow exercises both unsigned Inno Setup installers after the signed WebView2 lifecycle and migration tests. It downloads the compiler only on the disposable runner, checks the pinned SHA-256 of the upstream 6.7.3 installer, invokes the normal role preflight, compares installed payloads against the two publish trees and checks retention of synthetic profiles during independent uninstall. Production signing, user-visible installer language review and physical Windows qualification remain separate.
