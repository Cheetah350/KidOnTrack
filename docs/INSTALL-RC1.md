# KidOnTrack v0.9RC1 — installation and controlled acceptance

**Scope approved 2026-12-08:** RC1 native packages are for Android and Windows only. iPhone/iPad use the Safari-installed PWA, pending acceptance; native iOS and its distribution/signing/WidgetKit acceptance are deferred to RC2. Existing historical iOS simulator references describe development evidence, not release artifacts. See [installation overview](INSTALL.md).

**Active first-public-release policy (2026-12-03):** fresh installations target SQLite V21. Historical migration support is retained and synthetic older-schema fixtures must pass; no rollback to an older distributed server release is required or promised for this repository. A protected backup and restore with the matching current executable/image, integrity and foreign-key verification, and preservation of IDs/history remain mandatory. The historical instructions below apply only to an explicitly identified private development installation with its exact matching old binary; do not assume that one exists. Verified local web-shell generation recovery is separate.

For independent Windows Server and Client development installer recipes, see [INSTALL-WINDOWS.md](INSTALL-WINDOWS.md). No compiled installer is supplied or certified by that source recipe.

RC1 is not certified for production or public exposure. These steps are for an authorized human operator using an independent test instance. No automatic deployment or network configuration is performed. Keep the existing installation untouched until the physical acceptance gates are met.

## Authenticate a distribution kit before extraction or execution

The checksums inside a kit detect corruption but are not independent authenticity. Do not run `setup.sh` (especially as root) or load the image from an unverified archive. The verifier must come from a separately trusted exact source checkout, never from the archive being verified. Use an isolated trusted workstation with Python 3.9+ and OpenSSL 3 supporting Ed25519; no Internet or verifier installation is needed on the NAS itself. Keep the archive and trust inputs in a directory controlled by the operator, with no concurrent writers. CI artifacts remain unsigned for production; the CI acceptance signs with a temporary fixture key, verifies before extraction, and destroys that key. Fixture signatures are not release evidence of publisher identity.

Only after explicit owner authorization, on a trusted signing host, after checking the exact candidate CI, artifact, source and license gates, use a dedicated owner-controlled Ed25519 key outside both the source checkout and staging tree. Do not reuse the native shell key. This procedure does not create, obtain or authorize a production key.

    python3 packaging/rc1/kit_auth.py sign --archive /trusted/kit.zip \
      --signature /trusted/kit.sig.json --private-key /secure/kit-signing.pem \
      --commit "$APPROVED_COMMIT" --arch amd64

Record the public-key SHA256 (canonical Ed25519 DER SubjectPublicKeyInfo, not a hash of PEM text):

    python3 packaging/rc1/kit_auth.py fingerprint --public-key /trusted/kit-public.pem

The approved key fingerprint, full commit SHA and expected architecture must be obtained independently from the publisher via an authenticated channel. Do not derive the expected values from the downloaded kit, signature or an untrusted key. The public PEM may be distributed with the signature only if independently pinned. On the verification workstation:

    python3 packaging/rc1/kit_auth.py verify --archive /download/kit.zip \
      --signature /download/kit.sig.json --public-key /trusted/kit-public.pem \
      --commit "$APPROVED_COMMIT" --arch amd64 --expected-key-sha256 "$APPROVED_KEY_PIN"

Choose `arm64` only for an ARM64 target. Verification authenticates a domain-separated manifest containing the full archive size and SHA256, exact commit and architecture. The verifier checks the signature and streams the complete archive before parsing its internal COMMIT.txt. A mismatch, invalid/missing signature or wrong key refuses verification. Only after success extract the same verified bytes, transfer them by an operator-approved method and follow the fresh install procedure. Check the trusted archive digest again after transfer. Never turn off TLS or replace independent trust with the internal SHA256SUMS. For each architecture, preserve the signed manifest, independent fingerprint, exact SHA, final artifact hash and verification receipt. No publication or deployment authorized here.

## Fresh installation

Prerequisites: AMD64 Linux host, Docker/Compose or an AMD64 image built elsewhere, trusted private HTTPS endpoint, enough disk for the image and backups. The supplied compose file uses a single worker/container, 256 MiB memory limit and local SQLite data. The server runs as UID/GID 10001. The target legacy NAS hardware has not been validated with RC1.

From the RC1 checkout, on a fresh isolated test host:
```bash
docker build --platform linux/amd64 -t kidontrack:0.9.0-rc1 .
cp .env.example .env
chmod 600 .env
mkdir -m 700 data
sudo chown 10001:10001 data
```

Edit .env: keep MYROUTINE_BIND=127.0.0.1, MYROUTINE_SECURE_COOKIE=true, choose an unused port (default 8088) and set MYROUTINE_ORIGIN to the exact private HTTPS origin. Do not use the example domain literally. Configure the private HTTPS endpoint separately; ensure Host/origin handling and certificate trust match the actual browser URL. No public WAN exposure. Check that the backend port is not reachable by unauthorized LAN clients, especially with older Docker versions. Do not paste .env contents into logs.

Initialize only an empty database:
```bash
docker compose run --rm --no-deps kidontrack python -m kidontrack.cli init-admin --username admin --name Parent
docker compose up -d
docker compose ps
curl -fsS http://127.0.0.1:8088/api/health
docker stats --no-stream kidontrack
```
Compose v1 uses docker-compose instead. Do not use init-admin against an existing database. Sign in through the configured private HTTPS URL, create synthetic children, then issue a one-use invitation in Devices. For PWA, install from a compatible browser; use the invitation in the installed app if browser and PWA sessions are separate. Do not publish or log invitation tokens.

## Legacy NAS image transfer

On a separate build host with Podman:
```bash
podman build --platform linux/amd64 --format docker -t localhost/kidontrack:0.9.0-rc1 .
podman save --format docker-archive -o kidontrack-0.9RC1-amd64.tar localhost/kidontrack:0.9.0-rc1
sha256sum kidontrack-0.9RC1-amd64.tar > kidontrack-0.9RC1-amd64.tar.sha256
```
For an authorized manually built test image, transfer the image, independently recorded checksum and RC1 compose file by an operator-approved method. For a distributed kit, complete the independent detached signature verification above before extraction and image load. Verify the checksum after transfer. On the isolated target:
```bash
sha256sum -c kidontrack-0.9RC1-amd64.tar.sha256
sudo docker load -i kidontrack-0.9RC1-amd64.tar
sudo docker tag localhost/kidontrack:0.9.0-rc1 kidontrack:0.9.0-rc1
```
Use a separate data directory and nonconflicting container name/port for any side-by-side test. Verify the actual architecture, container startup, health and resource measurements. A successful hosted build does not prove that dependencies run without SSE4/AVX on the older NAS.

## Existing installations: migration and rollback

Do not overwrite the existing .env, data directory or old compose file. Record the exact old image/version and keep the old image locally. Stop writes and use the **old version's** documented backup CLI to create a unique SQLite backup; the module name differs on older MyRoutine releases. Verify the backup with SQLite integrity_check and retain a second protected copy outside the live data directory. Perform the migration first on a copy of that backup in an isolated test instance. The current RC1 schema is V21. Older V18/V19 development evidence remains historical; the current migration and restore fixtures are verified by the exact-candidate CI, not by a physical NAS test. Keep the pre-migration backup and matching old executable if one actually exists.

For rollback, stop the candidate, preserve a separate backup of new data if required, restore a copy of the pre-migration backup with its matching old executable/image and configuration. Do not start the old image against a migrated V21 database or use the RC1 restore command as a downgrade tool. A restore invalidates credentials on the restored candidate; device pairing may be necessary again. Never remove the data volume or use down -v. Keep backups private.

## Optional integrations and mobile

- Core web/PWA use does not require Google, Microsoft, Open-Meteo or other external providers.
- Web Push requires a real contact in KOT_VAPID_SUBJECT and a compatible browser, network and explicit permission. Actual delivery depends on the platform.
- See [calendar OAuth](CALENDAR-OAUTH.md), [school holidays](MANUAL-SCHOOL-HOLIDAYS.md), [weather](WEATHER.md).
- Android debug APK and iOS simulator artifacts are for evaluation, not signed distribution packages. Native signing and testing are separate.
- Keep the data directory and backup credentials protected. Do not expose remote administrative ports.

Complete the [grouped physical acceptance](PHYSICAL-ACCEPTANCE.md) for H01–H05 and H07–H12; H06 native Apple is deferred, not the Apple PWA. Follow the [single release record and signature gates](RELEASE-RC1.md#current-release-gate--rc1-not-authorization-to-distribute) before distribution.

## Corresponding Debian source preparation (distribution build host only)

The kit includes `licenses/debian-source.tsv`, `debian-source-plan.json` and `debian-docs.tar` under licenses. The latter preserves the exact image documentation/copyright tree; it is not the source packages. Both plan and binary/source identities are rechecked in CI after import.

Before distributing the final exact Linux image(s), on a separate trusted Debian-compatible build host with Python 3.11+ and adequate storage, configure authenticated deb-src indexes for the exact source versions in the plan (Debian archive/snapshot and security indexes as appropriate). Retain the signed Release/InRelease and Sources metadata; never set trusted=yes, allow unauthenticated packages or substitute a newer source when an exact version is unavailable. Use a fresh operator-controlled destination and an unprivileged user. From an independently trusted checkout:

    python3 scripts/debian_sources.py /trusted/kit/licenses/debian-source.tsv
    python3 scripts/debian_sources.py /trusted/kit/licenses/debian-source.tsv --collect /trusted/debian-sources > /trusted/debian-source-receipt.json

The first command only groups exact source identities; the second downloads only exact source sets without extraction, compilation or installation, and verifies DSC identity, listed file sizes/SHA256 and set completeness. APT uses the authenticated indexes configured on that build host; a DSC checksum check alone is not independent publisher authentication. Reused existing sets are marked checksum-only and need their original authenticated retrieval evidence. A failed/missing version is a distribution blocker, not permission to change the version. Preserve the receipt, source sets, upstream notices and matching build scripts alongside the approved final artifacts; repeat/merge only identical exact source sets for the second architecture. This procedure does not run on the family NAS and is not yet a completed source delivery or legal clearance. No production publication authorized.

### Source acquisition on the trusted build host

For the verified base 4267bf7, both image inventories resolve to the same 69 source/version pairs. Merge the two exact verified inventory files with `sort -u amd64-debian-source.tsv arm64-debian-source.tsv > debian-source-union.tsv`, then run `bash scripts/collect_debian_image_sources.sh debian-source-union.tsv /path/to/controlled/source-output` and `bash scripts/collect_ocr_sources.sh /path/to/controlled/source-output`. Keep actual archives and authenticated retrieval evidence together; do not rely on short-lived CI receipts. The Debian procedure uses a disposable pinned runtime base, not host APT changes, and refuses unavailable exact versions. On the final candidate verify inventories anew. The py-vapid upstream Python source archive is included in distribution and compared to the actual wheel. No family NAS or deployment action is part of these commands.

### Retention gate for the actual source files (Devel 28)

Use a new controlled output directory for each acquisition; the two collectors may share it but reject pre-existing source directories. Preserve the actual Debian Sources indexes under source-indexes/, InRelease metadata, download receipts and archives together. The collectors now automatically recheck retained bytes before reporting success. Before authorized distribution, re-run from the trusted exact checkout, using the union of inventories extracted from the final verified kits, not merely the historical receipt:

    python3 scripts/verify_distribution_sources.py debian /trusted/source-output --inventory /trusted/debian-source-union.tsv
    python3 scripts/verify_distribution_sources.py ocr /trusted/source-output

Preserve the complete output on the controlled distribution build host. The verification checks all source identities, DSC and file hashes against original trusted acquisition receipts, retained index hashes and the exact pinned OCR archives/core gitlinks. It refuses receipt-only outputs, missing or changed files, stale source versions and checksum-only Debian acquisition without an original download receipt. Treat the receipts as trusted, immutable acquisition records, not independent signatures. Non-core OCR gitlinks are explicitly reported as unverified. A passing retention check is not independent APT signature revalidation, a reproducible build or legal clearance. The CI jobs retain only small receipts; successful re-verification on a disposable runner does not constitute durable delivery. Store actual sources and make the required sources available alongside the exact approved binaries before publication. No additional work on the family NAS is needed.

### Bind source retention to the exact authenticated Linux distribution (Devel 30)

Run from an independently trusted checkout of the exact candidate, on the distribution build host with Python 3.11+ and OpenSSL 3. Use a protected directory without concurrent writers. The following example assumes both final Linux ZIPs and detached signatures, the independently trusted public key and its externally recorded fingerprint, and an authorized candidate commit. Substitute real paths and values; no production key is generated here.

```bash
args=(--amd64-kit /trusted/amd64.zip --amd64-signature /trusted/amd64.sig.json
      --arm64-kit /trusted/arm64.zip --arm64-signature /trusted/arm64.sig.json
      --public-key /trusted/public.pem --commit "$CANDIDATE_SHA"
      --expected-key-sha256 "$TRUSTED_FINGERPRINT")
python3 scripts/verify_release_sources.py inventory "${args[@]}" > /trusted/debian-source-union.tsv
bash scripts/collect_debian_image_sources.sh /trusted/debian-source-union.tsv /trusted/source-output
bash scripts/collect_ocr_sources.sh /trusted/source-output
```

Preserve the actual Unicode source evidence (not only the JSON receipt) in /trusted/source-output/unicode: IdnaMappingTable.txt, mappingTable.json and LICENSE-Unicode-DFS-2015.txt, plus NOTICE.txt and the original evidence/receipt. The exact verified Devel 29 artifact is [16344853647](https://github.com/Cheetah350/KidOnTrack/actions/runs/48427013027/artifacts/16344853647); the source and table SHA256 and the npm lock identity are independently pinned in the verifier. If the artifact expires, repeat the versioned acquisition and exact table comparison described in OCR-SOURCE-PROVENANCE.md. Do not fetch a moving Unicode URL or accept a changed lock without requalification.

```bash
python3 scripts/verify_release_sources.py verify "${args[@]}" \
    --sources /trusted/source-output > /trusted/retention-report.json
```

The report binds the verified Linux kit digests, commit, architectures, key fingerprint and inventory digest to the actual retained source checks. It is not a signature itself, nor a distribution authorization. The inventories are read only after detached authentication, with no ZIP extraction; the two source plans must match the inventories and the merged inventory must be consistent. The verifier rejects receipt-only outputs. Keep the actual source directories and original trusted acquisition receipts durably, and make corresponding sources available alongside the exact approved binaries as required by the licenses. Non-core OCR gitlinks are still reported, not automatically closed; full linked-object/source correspondence, independent APT signature revalidation, other platform distribution checks, semantic review, production signing and physical acceptance remain separate gates. The fixture-signed CI/development kits do not prove publisher identity.

### Devel 32 — original InRelease retention evidence

Keep each collector-generated `debian-<phase>-metadata.sha256` receipt with its original trusted acquisition records. Each row binds the actual nonempty InRelease file name, SHA256 and size; the verifier rejects missing, additional or altered files. Older receipt sets lacking this original manifest must be reacquired and requalified, not patched after the fact. Maintain an authenticated receipt channel; this check does not replace independent archive-signature validation or durable source availability.
