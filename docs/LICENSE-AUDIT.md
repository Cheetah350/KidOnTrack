# RC1 third-party license review

**Post-Astra checkpoint (2026-12-05).** Five independent findings (A1/A3/A4 P1; A2/A5 P2) have correction candidates in four commits through `cdcd13c80b0d0ddff750eafa8ad78e2e6228318d`. 160 targeted local assertions pass (112 added); real npm vendoring, native SDK/physical acceptance and remaining RC1 gates still open. See [independent audit](ASTRA-AUDIT-RC1.md) and [resolution/evidence](ASTRA-AUDIT-RC1-RESOLUTION.md). No CI or release authorized.

**OCR model notices (A4).** The four `@tesseract.js-data/*@1.0.0` integerized Best models are checked against the pinned [Naptha tessdata tree](https://github.com/naptha/tessdata/tree/806cd9adc8c6e8abc11c782db1818c990576bebc/4.0.0_best_int) and its [Tessdata Best submodule](https://github.com/tesseract-ocr/tessdata_best/tree/e9f15884bc503cf905c8a1dbbc9cb14458152628). The original Apache-2.0 texts are retained verbatim in `scripts/ocr/licenses/`; model-specific generated notices include provenance and exact SHA-256. npm wrapper MIT metadata does not establish model licensing. Actual vendoring, transitive notices and built artifact acceptance remain open.

**Android development dependency (2026-12-03):** `org.bouncycastle:bcprov-jdk15to18:1.87` is declared in Gradle for lightweight Ed25519 verification. [Maven Central](https://central.sonatype.com/artifact/org.bouncycastle/bcprov-jdk15to18), [upstream MIT-style license](https://www.bouncycastle.org/about/license/). Retain exact JAR license/notice and audit embedded/transitive components before distribution. The exact dependency has not been restored or built; isolated JVM contracts used 1.80 only. No APK distribution authorized.


**2026-12-03 development addendum:** standalone Windows verification candidate pins BouncyCastle.Cryptography 2.7.0; official package and upstream license information reviewed at source level, including the package's modified Bzip2 notice. Now referenced by the Windows client source in the signed-shell integration; no built artifact verified. Exact package restore, transitive license/security audit and redistribution verification pending; do not ship before acceptance.

Review date: 2026-12-02. Source baseline: `e7a1f1bb9f9ad273d871a44aa32265a309f7f60b`. Scope: tracked source and dependency declarations, not a built artifact or legal certification.

## Python direct dependencies

| Package | RC1 pin | Upstream license | Evidence |
|---|---|---|---|
| FastAPI | 0.165.0 | MIT | [project](https://pypi.org/project/fastapi/); exact wheel pending |
| Uvicorn | 0.55.0 | BSD | [project and release](https://pypi.org/project/uvicorn/); exact wheel notice pending |
| argon2-cffi | 25.1.0 | MIT | [release](https://pypi.org/project/argon2-cffi/25.1.0/) |
| qrcode | 8.2 | BSD (metadata also lists Other/Proprietary) | [release](https://pypi.org/project/qrcode/8.2/); inspect actual license text |
| pywebpush | 2.5.0 | MPL-2.0 | [release](https://pypi.org/project/pywebpush/2.5.0/) |
| cryptography | 50.0.2 | Apache-2.0 OR BSD-3-Clause | [project](https://pypi.org/project/cryptography/); exact wheel and bundled OpenSSL notices pending |
| pypdf | 7.2.0 | BSD-3-Clause | [release](https://pypi.org/project/pypdf/7.2.0/) |
| defusedxml | 0.7.1 | PSF license | [release](https://pypi.org/project/defusedxml/0.7.1/) |

The constraints file is an observed package snapshot, not an exhaustive, platform-specific resolved lock. It does not establish what is shipped. Certifi 2026.11.20 is [MPL-2.0](https://pypi.org/project/certifi/2026.11.20/); pywebpush is also MPL-2.0, not MIT. Preserve their license notices and source availability obligations for covered files; do not relicense third-party files as AGPL. See [GNU license compatibility guidance](https://www.gnu.org/licenses/license-list.html), including the MPL secondary-license caveat. Check actual packages including py-vapid, http-ece, native extensions, and any bundled C/Rust libraries. No direct Python dependency identified here requires replacing AGPL for KidOnTrack source. This does not resolve all transitive licenses.

Run the read-only inventory on an actual RC1 image, separately for every architecture, or in a disposable environment using the exact Dockerfile installation command. The inventory reports installed distribution versions, license metadata, hashes of retained notice files and native library filenames. It does not download, install, import application dependencies, or certify compliance. Review missing/ambiguous declarations and actual license contents separately. The script's presence is not evidence that a release image has been scanned.

```bash
# Replace IMAGE with the exact existing RC1 image reference or ID.
podman run --rm -i --network none --entrypoint python IMAGE - \
  < scripts/audit-python-licenses.py > /tmp/kidontrack-python-licenses.json
```

Record image digest, architecture, build commit, OS package inventory and relevant notices separately. Never publish host-specific reports containing private information without review.

## Tracked data and artwork

- 61 SVGs in kidontrack/static/icons; retained Font Awesome Free license file and sampled 6.7.2 SVG headers identify CC BY 4.0, copyright 2024 Fonticons, Inc. Full per-file verification remains to be recorded. No tracked font files in the tree. Retain the attribution.
- Branding documentation records the two owner-selected generated illustrations and derived launcher assets. Screenshots were previously reviewed against synthetic fixtures. Owner should confirm rights to release generated artwork; no third-party ownership or exclusive copyright is asserted by this audit.
- No tracked OCR model binaries, WASM, PDF, ICS, archives, native executables or fonts found by extension in the source tree. They may be generated or fetched by build scripts.
- School-calendar source copies: 36 Flemish periods (2026–2030) and 32 FWB periods (2026–2029) in kidontrack/manual_holidays.py. Only date pairs and labels are transcribed, no original PDFs or graphics. [Flanders website terms](https://www.vlaanderen.be/over-vlaanderenbe/disclaimer) permit information reuse; retain attribution and distinguish the copied factual dates from official authentic documents.
- [FWB website conditions](https://www.enseignement.be/en/conditions-dutilisation) restrict commercial reproduction of site information; public accessibility is not by itself a general commercial redistribution license. The code reproduces factual dates, not the protected PDF layouts. Belgian Code of Economic Law XI.172 §2 excludes official acts from copyright ([Chamber explanation](https://www.dekamer.be/kvvcr/showpage.cfm?html=%2Fsite%2Fwwwroot%2Fsearchlist%2FfaqF.html&language=fr&section=%2Fsearchlist)); see [school-rhythm decree](https://etaamb.openjustice.be/fr/decret-du-31-mars-2022_n2022040888.html). This does not establish that the specific website/PDF compilation is an official act or resolve database rights. Obtain confirmation or independently reconstruct and verify dates from official acts/appropriately licensed data before unrestricted publication. Do not silently remove offline functionality or relabel third-party data as AGPL. FWB redistribution clearance remains open.

## Native distributions

- Android: AndroidX WebKit 1.13.0 runtime, JUnit 4.13.2 test only, Android Gradle plugin 8.7.3 build only. Inspect resolved AAR/JAR license files and APK contents. Android/iOS system runtimes are distinct from the project source.
- iOS project has no declared external Swift package dependencies; check actual linked frameworks, Apple distribution terms and AGPL obligations before distribution. No App Store approval claimed.
- Windows: WebView2 SDK 1.0.4370.26 is a reference in the client project. Follow [Microsoft redistribution instructions](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution) and the exact SDK terms. Prefer the official Evergreen runtime installation route where suitable. PyInstaller's [license exception](https://github.com/pyinstaller/pyinstaller/blob/develop/doc/license.rst) permits licensing generated applications independently, subject to all dependencies' terms; check the pinned 6.22.3 distribution and bootloader notices. Audit the frozen Python backend and .NET dependencies.
- OCR: npm lock declares MIT, Apache-2.0 and BSD-2-Clause; [Naptha data provenance](https://github.com/naptha/tessdata) identifies the integerized Best models and [upstream Apache-2.0](https://github.com/tesseract-ocr/tessdata_best/blob/main/LICENSE). Preserve model-specific notices and verify exact files; do not rely solely on MIT wrapper metadata. Audit generated WASM, PDF worker and compiled dependencies before redistribution.

## Remaining publication gates

Source: confirm FWB date reuse and artwork rights; complete tracked asset attribution review, remaining privacy/history review, and owner approval. Gitleaks initial scan had five reviewed synthetic fixture matches; owner accepted closure, rerun with the narrow allowlist has not been independently observed. No CI or runtime build was executed for this review.

Artifacts: actual runtime inventories, license/NOTICE texts, native and OS components, corresponding-source arrangements, OCR and model provenance, exact-build acceptance and signed packages where applicable. No public binary or source release is authorized by this report.

## Windows discovery dependency follow-up

Windows build requirements now include zeroconf 0.154.0 (LGPL-2.1-or-later; [upstream](https://pypi.org/project/zeroconf/0.154.0/)). The frozen server helper and independent client helper are development-only; identify exact wheels/transitives, include license texts, provide applicable corresponding source and a compliant replacement/relinking mechanism before distributing either package. Source-level tests used doubles without installing the library. No change to Docker/NAS core dependencies, no binary license clearance claimed.

## FWB factual-date provenance follow-up (2026-12-05)

Owner clarified that KidOnTrack distributes only the factual dates/short labels in code or data, never the source calendar PDFs or their presentation. The official normative sources have been identified: 17 October 2025, NUMAC 2025008011 ([Gallilex 53760](https://gallilex.cfwb.be/textes-normatifs/53760)); 4 September 2026, NUMAC 2026006579 ([Gallilex 54173](https://gallilex.cfwb.be/textes-normatifs/54173)) and NUMAC 2026006583 ([Gallilex 54174](https://gallilex.cfwb.be/textes-normatifs/54174)). Belgian Code of Economic Law XI.172 §2 excludes official acts from copyright. The school-calendar portal's own reproduction conditions remain distinct from the statutory dates; the project must not redistribute its protected PDF design or other materials.

Cross-check: all 32 existing inclusive date pairs match the manually reconstructed date ranges from the [official compulsory-school calendar HTML](https://www.enseignement.be/calendrier-scolaire), accessed 2026-12-05, using the existing August 2026–July 2029 coverage. Summer intervals end before the next school year's rentrée, with first/last intervals clipped to the stated coverage. Ascension 2027/2029 is already covered by spring breaks, not separately duplicated. The compulsory-school HTML has an apparent typo in the start year of Christmas 2028–29; the 2028–29 academy table and indexed official act text confirm December 2028, consistent with the stored pair. A targeted V8 comparison of the 32 exact source pairs against these reconstructed ranges passed. This is a factual consistency check, not an exhaustive independent transcription from the three official acts: access to the full normative pages was unavailable during this check. PUB-02 remains pending final direct act verification and publication clearance, including historical copies. No change to dates, functionality or distribution rights claimed.

## Owner decisions (2026-12-05)

The owner confirmed retention and public use of the two project-generated logo/icon illustrations and their derivatives; see [branding provenance](branding/README.md). No change to images, third-party notices, or the project licence. PUB-03 owner approval recorded; no claim of exclusive copyright or exhaustive trademark clearance. The owner confirmed that only independently usable factual school dates and short labels are to be distributed, never FWB PDFs, graphics or layouts. Preserve the existing offline calendar functionality. The previous cross-check and official-act references remain the evidence; complete direct verification of the normative sources and review of historical copies are still required before final publication clearance. The owner explicitly declines publication of the historical personal Git email; PUB-01 remains blocking until history and GitHub exposure are sanitized and checked. Do not write the actual email in tracked files.
