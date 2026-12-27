# Windows RC1 — KidOnTrack Setup

## Premier PC familial

Le paquet de développement n’est pas signé. Pour les essais autorisés, récupérez l’archive `windows-rc1-unsigned-development-shell-fixture` d’une exécution Windows RC1 avec `upload_artifacts` activé. Testez-le uniquement dans une machine Windows isolée avec des données fictives. Pour une famille, attendez un paquet signé, vérifié et autorisé. Ne désactivez aucune protection Windows.

1. Extrayez le kit Windows vérifié. Dans le dossier `installers` du kit, ouvrez **KidOnTrack-Setup-0.9RC1-x64-unsigned.exe** sous votre compte habituel. Sélectionnez **Français**. La compilation locale place le même fichier dans `out\installers`.
2. Choisissez **Serveur et client sur ce PC** pour commencer. Si votre famille a déjà un serveur, choisissez **Client uniquement**. Choisissez **Serveur uniquement** pour héberger les données sur un PC distinct. Le client nécessite WebView2.
3. En fin d’installation, cochez l’ouverture du serveur si vous voulez le configurer immédiatement. Sinon, lancez **KidOnTrack Server** depuis le menu Démarrer. Son icône se trouve près de l’horloge, parfois parmi les icônes masquées.
4. Si tous les comptes utilisent ce PC, conservez **Cet ordinateur uniquement** avec `https://localhost:8443`. Pour un téléphone ou une tablette, choisissez avant de générer le certificat une adresse IPv4 privée stable du PC. Sur un autre appareil, localhost désigne cet appareil. Le choix de l’adresse affecte les associations et le stockage hors ligne. N’ouvrez aucun port Internet.
5. Avec une adresse privée, passez à la création du compte parent. HTTPS se configure automatiquement et le serveur affiche un QR à scanner dans [Android](ANDROID-QR.md) ou sur [iPhone et iPad](IOS-PRIVATE-QR.md). Le menu de connexion permet de le retrouver. Sur ce PC uniquement, générez le certificat avec le bouton prévu. Pour le client Windows ou le navigateur, exportez le certificat public dans un nouveau fichier .cer, ou sélectionnez votre certificat et votre clé PEM dans les réglages avancés. Notez l’empreinte SHA-256 affichée sur le serveur. Ne partagez jamais le fichier de clé ni le profil. [Vérifiez la confiance HTTPS](LOCAL-HTTPS.md) avant de vous connecter. Aucune autorité de confiance n’est ajoutée automatiquement.
6. Créez le compte parent avec un mot de passe de 12 à 128 caractères. Le démarrage à l’ouverture de votre session Windows est facultatif. Pour changer ce choix, utilisez l’icône du serveur près de l’horloge.
7. Attendez la confirmation HTTPS dans le menu du serveur. Lancez **KidOnTrack Client**, vérifiez l’adresse proposée et connectez-vous. Sur un autre PC, utilisez l’adresse HTTPS privée ou le lien d’invitation à usage unique.

### Vérifier le certificat public sur Windows

Sur chaque PC concerné, comparez le résultat de la commande suivante avec l’empreinte affichée directement par le serveur. Adaptez le chemin au fichier exporté. En cas de différence, arrêtez-vous.

```powershell
Get-FileHash -Algorithm SHA256 -LiteralPath ".\KidOnTrack-trust.cer"
```

Ajouter une autorité de certification étend la confiance de votre compte à d’autres applications. Après vérification et seulement si vous acceptez cette portée, ouvrez le fichier .cer, choisissez **Installer le certificat**, **Utilisateur actuel**, puis **Autorités de certification racines de confiance**. Respectez les règles de votre organisation. Si Windows refuse ou si une alerte persiste, arrêtez-vous et faites vérifier le certificat et l’adresse. Pour exporter de nouveau le certificat public, utilisez les informations de connexion du serveur. Supprimez la confiance devenue inutile après avoir vérifié l’identité exacte du certificat.

## First family PC

Use only a verified package on an isolated Windows test PC with synthetic data. This development build is unsigned. Wait for an authorized, signed release for family use. Keep Windows protections enabled.

1. Extract the verified Windows kit and open **KidOnTrack-Setup-0.9RC1-x64-unsigned.exe** in its **installers** folder under your normal account. Select **English**. For a local build, open the file in `out\installers`.
2. Choose **Server and client on this PC** for a first PC. Select **Client only** if another computer stores your family's data, or **Server only** for a dedicated host. WebView2 is required for the client.
3. Optionally select the launch checkbox at the end. With both roles installed, start **KidOnTrack Server** first. Its menu lives in the notification area near the clock.
4. Keep **This computer only** for a single PC. For a phone or another computer, first choose a stable private IPv4 address. The default `https://localhost:8443` works only on the server PC. The address identifies the offline profile. Keep Internet ports closed.
5. For a private LAN address, create the parent account to configure HTTPS and display the QR code. Scan it with the Android or iOS app. The connection details menu also shows this code. For PC-only use, generate a local certificate. For the Windows client or browser export only the public .cer file to a new destination. Alternatively select a trusted PEM certificate and matching private key in advanced settings. Never share private keys. Follow [local HTTPS](LOCAL-HTTPS.md). For generated certificates, compare the SHA-256 hash from the PowerShell command above on every PC with the fingerprint shown directly on the server. Stop on mismatch. Adding a trusted root extends trust across applications. Only if you accept this scope and local policy allows it, open the verified .cer and choose **Install Certificate**, **Current User**, **Trusted Root Certification Authorities**. No automated trust installation. Never bypass certificate errors.
6. Create the first parent with a 12–128 character password. Starting the tray at Windows sign-in is optional and can be changed later. Once the server menu confirms trusted HTTPS, open **KidOnTrack Client** from Start. Verify its suggested address before connecting. On another PC use the private HTTPS address or an invitation link.

## Installation behavior and acceptance

The setup wizard embeds the two standalone role installers. Both are still available independently. Each role keeps its own fixed path, checks, Start menu entry and uninstaller. Existing roles must be closed, backed up and removed before reinstalling them. If only one role is missing, install that role alone. If the second installation fails after the server succeeds, keep the working server, investigate the failure and retry **Client only**. Setup does not roll back an already installed role. It does not erase family profiles or change trust, router or firewall configuration.

For automated tests on a disposable Windows runner only, use `/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /LANG=fr /KOTROLE=both`. An explicit choice of `server`, `client` or `both` is mandatory in silent mode. Silent setup never opens either application. The GUI offers English, French, Dutch and German.

## Native backup export candidate

In the independently signed Windows client, an authenticated full parent may initiate online backup export and choose a protected local NTFS destination. The candidate streams to disk instead of building a JavaScript Blob, checks SQLite header/length, rechecks the same live identity before publication, and never overwrites an existing destination file. The destination is created exclusively with a protected Windows ACL and delete-on-close armed, then renamed by handle after final authorization; publication clears that disposition on the same handle. Unsupported filesystems, network shares and redirected paths fail closed rather than falling back to an unprotected plaintext file. Exported SQLite data is not encrypted: use protected storage and restrict access. An incomplete .partial file from an earlier build must never be restored; do not bulk-delete files in user-selected folders. On Windows, test real NTFS ACL, process termination after flush/rename, cancellation, disk space, publication, revocation and restoration on a synthetic test profile. Cross-compilation on Linux does not verify the Windows-specific behavior. Run the native contracts on Windows before acceptance. The browser path remains separate.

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

By default the build creates both role packages, hashes each fresh output and builds the single setup wizard from them. The wizard checks each selected file against its embedded SHA-256 before running it. These consistency checks do not authenticate the unsigned outer package. Use --role server or --role client to build just one standalone installer. Keep the staging trees unchanged during validation and compilation. Never bypass a refusal without inspecting the cause. The preflight checks PE machine headers, known profile names/extensions, exact license notices, role mixing and reparse points; it is not a complete binary/secret/license audit. Output is expected under out/installers with distinct names ending in x64-unsigned.exe. No automatic launch, publication or signing. Verify outputs and record exact tool and source versions, hashes, dependency provenance and source availability. Do not distribute unsigned development installers.

## Install, upgrade and uninstall acceptance

1. Exercise both standalone installers and each choice in the combined wizard on a clean VM. For the individual installers, verify separate Start menu shortcuts and uninstall entries, no elevation requested, no automatic launch or autostart, and no new service, firewall/router rule or certificate-store entry. Open the desired application manually. Follow LOCAL-HTTPS.md for first setup and trust.
2. Before upgrade or removal, synchronize pending child operations where possible. Record unsynchronized operation IDs in a protected synthetic acceptance fixture. Close the Client and explicitly stop/exit the Server tray and verify its backend/discovery processes have ended. Disable the optional server autostart if desired. Back up the database using the version's supported SQLite backup procedure (see INSTALL-RC1.md); keep configuration, certificate/key and profile backups private and protected. Never copy a live SQLite database as a substitute for a consistent backup.
3. Use the existing role's Windows uninstall entry. Uninstall removes installer-owned binaries/shortcuts and only the server autostart value that exactly matches the installed server's quoted executable path. It intentionally retains both roles' data profiles and trust. A portable build's startup value must not be deleted. No broad directory deletion. If a program directory remains, inspect it; remove only an empty program directory, never a data profile.
4. Install the new package. The fixed program path and refusal of existing directories deliberately require a clean binary reinstall instead of an in-place merge. Verify existing profiles reopen, exact offline operations persist, and normal TLS verification remains enabled. Test interrupted installation/uninstall with synthetic data. Do not use this as a database downgrade mechanism; rollback requires the matching old binaries and a compatible pre-upgrade backup as described in INSTALL-RC1.md.
5. For deliberate client data removal, use its existing Forget this server flow only after synchronizing or explicitly accepting loss of queued work. Uninstall by itself is not a privacy wipe. A server profile removal is a separate owner-controlled data-destruction decision, not an installer option.

Record Windows version, exact commit and compiler versions, actual x64 payload checks, installer/uninstaller hashes, screenshots in EN/FR/NL/DE, coexistence, startup behavior, denied unsafe paths, busy-app refusal, retained profiles, interrupted upgrade, offline cold start, signature validation and source/license audit. All of these remain pending until run. No CI, production deployment or publication without owner approval.

## Signed-shell client build

Release client builds require a dedicated verified `kot-shell` export and independently authenticated release pins (raw Ed25519 public key, its SHA-256 fingerprint and exact bundle ID). Supply `-p:KotShellAssets=...`, `-p:KotShellKeyHex=...`, `-p:KotShellKeySha256=...` and `-p:KotShellBundleId=...` to `dotnet publish`. The manual CI recipe uses an ephemeral development key only. The public package is included under `out/client/kot-shell`; the verifier is now a runtime dependency. Verify the signed client distribution itself before installation. Existing legacy profiles are refused, not erased or implicitly migrated. Do not clear queued operations to make acceptance pass. Clean signed profiles, upgrades between compatible signed builds and the legacy migration gate must be tested separately.

### Cache-only Windows profile transition

The signed Windows client now verifies the bundled shell first, opens an initially blank WebView2 on the same existing profile, clears only ServiceWorkers, CacheStorage and DiskCache, then atomically writes the signed-profile marker and attaches verified routing before navigation. It does not clear cookies, IndexedDB or LocalStorage. If cleanup or marker commit fails, the client refuses navigation; the next signed launch retries. An interrupted explicit legacy purge remains blocked. Test real profile/session, all pending operation IDs and worker removal on a synthetic VM before accepting this migration. Existing Web Push registrations are removed by this transition; verify native notification requirements separately. No legacy network-only downgrade after completion.

The RC1 Windows workflow exercises the two standalone installers and all three choices of the unsigned setup wizard after the signed WebView2 lifecycle and migration tests. It downloads the compiler only on the disposable runner, checks the pinned SHA-256 of the upstream 6.7.3 installer, invokes the normal role preflight, compares installed payloads against the two publish trees and checks retention of synthetic profiles during independent uninstall. For a development artifact, dispatch that workflow on the RC1 branch with the optional upload_artifacts input enabled and extract windows-rc1-unsigned-development-shell-fixture. Production signing, user-visible installer language review and physical Windows qualification remain separate.

## Replaceable Windows DNS-SD library (LGPL)

Both PyInstaller builds must use `--additional-hooks-dir windows/pyinstaller-hooks`. On an isolated build machine, after normal notice staging, obtain the exact zeroconf 0.154.0 source distribution from https://pypi.org/project/zeroconf/0.154.0/ and run:

    python scripts/stage-windows-frozen.py out/server server PATH_TO/zeroconf-0.154.0.tar.gz
    python scripts/stage-windows-frozen.py out/client client PATH_TO/zeroconf-0.154.0.tar.gz

The script verifies the pinned upstream SHA-256, includes the source archive under `licenses/sources/`, inventories actual CArchive/PYZ/base-library entries and hashes every file in the frozen companion. It refuses embedded zeroconf modules and runs original/replacement/restored diagnostics on disposable build trees before installer construction. `licenses/runtime/frozen-python.json` records that evidence; distribution candidates inferred from installed package metadata are not exhaustive ownership proof. Do not use the staging script on an installed family system.

For user-controlled replacement, first stop the server tray/backend or client/discovery helper completely. In the corresponding program directory, the external package is `KidOnTrack.Backend/_internal/zeroconf` or `KidOnTrack.Discovery/_internal/zeroconf`. Keep the original package and metadata outside the application tree as a backup. Build or obtain a trusted compatible CPython 3.13 Windows x64 wheel from the accompanying source or modified source; replace the **entire** zeroconf package directory (including native extensions and any cached bytecode) and its matching `.dist-info` directory with the corresponding wheel contents. Do not modify the main executable, verified web shell, trust store, configuration or family profiles. Use a matching ABI and maintain compatible dependencies; no automatic download or update is performed. Run `KidOnTrack.Backend.exe check-zeroconf` or `KidOnTrack.Discovery.exe --check-zeroconf` from its companion directory. The diagnostic constructs a local ServiceInfo without network activity; inspect reported distribution/library and success flag. Restart and exercise actual LAN discovery on a synthetic test instance; if incompatible, stop processes and restore the saved package and metadata. Modifying the installed library changes the distributed file hashes; this is a deliberate user modification, not a bypass of HTTPS, shell signatures or origin verification. A marker-only replacement probe demonstrates replaceability, not arbitrary future wheel compatibility or legal certification. Final artifact, source and license obligations still require human review.

The installer preflight also requires the staged frozen inventory, the pinned source archive and the original replacement receipt. It reopens the actual PyInstaller archives and rehashes the companion payload before compiling either role. A changed or missing file, archive or source refuses compilation. Use the same trusted PyInstaller build environment. This verifies consistency with staging; it is not an independent signature on the build report or proof of legal clearance. Production-signing steps that alter binaries require new final artifact evidence, not a bypass of the check.

Before local installer preflight, stage the two checksum-pinned MPL source archives into each publish tree using `python scripts/stage_mpl_sources.py fetch out/server/licenses/sources` and `python scripts/stage_mpl_sources.py fetch out/client/licenses/sources`. This uses HTTPS on the build host only, never on a family device; the preflight verifies the bytes again without downloading. See [license register](LICENSE-AUDIT.md) for the remaining py-vapid and other corresponding-source obligations. The version check on the CI build environment does not by itself prove wheel-to-source byte equivalence or complete frozen component attribution.

For the additional package-byte correspondence gate, in the same trusted Python/PyInstaller build environment, after the two sdist archives are staged, for **each** role (server/client):

```powershell
$role = 'server'  # Repeat with client.
python scripts/verify_mpl_runtime.py fetch-wheel "out/$role/licenses/sources"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python scripts/verify_mpl_runtime.py compare "out/$role/licenses/sources" | Set-Content -Encoding utf8 "out/$role/licenses/mpl-build-inputs.json"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
```

The first command downloads only the exact pinned pure-Python wheel on the build host; the second reads the actual installed package files against the sdists/wheel without extracting or importing upstream code. Installer validation recomputes the receipt and refuses missing or mismatched evidence. This verifies build input package bytes, not complete frozen bytecode-to-source or legal clearance. See [license audit](LICENSE-AUDIT.md). No Internet requirement on the installed client.

After source staging and build-input correspondence, retain the actual frozen MPL module/data report for each role in the same trusted Python environment:

```powershell
$role = 'server'  # Repeat with client.
python scripts/verify_windows_mpl.py "out/$role" $role | Set-Content -Encoding utf8 "out/$role/licenses/mpl-frozen.json"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
```

The installer preflight recomputes this evidence, in addition to the prior frozen inventory, LGPL replacement and source checks. The new report covers actual PYZ code and external package data for the three staged pure-Python MPL packages. It is not complete DLL/native/.NET source correspondence or a release signature.

Devel 26: the installer source staging now also includes the actual 17-file py-vapid upstream Python archive and verifies the installed wheel package against it. Candidate Windows CI required; other native/.NET obligations remain open.
