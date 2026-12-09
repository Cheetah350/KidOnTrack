# RC1 third-party license review

**Devel 29 — attribution SDK/Unicode and legacy recovery wording (2026-12-09).** Exact base `b9f6b2a`: [main](https://github.com/Cheetah350/KidOnTrack/actions/runs/48422707604), [Windows](https://github.com/Cheetah350/KidOnTrack/actions/runs/48422708175), [ARM64](https://github.com/Cheetah350/KidOnTrack/actions/runs/48422711232), [security](https://github.com/Cheetah350/KidOnTrack/actions/runs/48422708808), [source evidence](https://github.com/Cheetah350/KidOnTrack/actions/runs/48422711252) all green (5/5 workflows, 11/11 jobs, 1040 pytest). Actual Debian 69 sets/222 files and OCR 15 archives/9 core gitlinks verified on that SHA. Candidate: nine exact additional upstream notice blobs, byte-preserving staging into the already signed OCR notices, explicit historical Unicode transformation attribution, one-shot exact npm table comparison with versioned Unicode 8.0.0 candidate, and correction of two misleading legacy read-only labels across 34 locales (four primary translations, 30 existing English safety fallbacks). Local 17 distinct targeted pytest, synthetic Node notice routing/tamper rejection, locale runtime and full structural inventory (33,558 entries, 0 errors/flags) pass. Exact upstream notice Git identities and candidate technical/locale file identities verified via GitHub. Real npm/Unicode match, signed pack, native and complete candidate CI required; not proof of actual linked SDK objects, semantic certification, durable source delivery or production/physical/independent acceptance. No new deferral or publication.

**Devel 28 — source retention gate (2026-12-09).** Exact base `39115c32`: 5/5 workflows, 9/9 required jobs, 1038 pytest, 34 languages/33,558 entries, 0 structural errors or review flags. Actual AMD64/ARM64 inventories independently downloaded and hash-checked; both byte-identical to the prior collection inventories (97 rows each, 181 distinct combined, 69 source/version pairs). Candidate retains actual Debian Sources indexes and rejects stale collection destinations, checks original download receipts, DSC/file hashes, index hashes, all pinned OCR archive bytes and nine core gitlinks; five other gitlinks remain unverified. Five targeted local pytest passed on restored exact base with candidate files. Real collection/recheck and exact candidate CI required; CI receipts alone remain insufficient for durable distribution, no production signature, semantic certification, independent closure or physical acceptance claimed. No new deferral or publication.

**Devel 27b — reviewed scanner finding and verified receipts (2026-12-09).** Exact `b0697189`: archive, AMD64 container and ARM64 pass at checkpoint; security dependency analysis passes but Gitleaks reports exactly one generic-api-key hit in source registry in both scans. Actual pinned rule reproduced with Go RE2 and entropy on restored exact source; only match is the public upstream py-vapid test-file Git blob, independently verified against upstream and the 17-member archive. Candidate exact rule/line/path exception, all other checks unchanged. 63 targeted local pytest and actual Node provenance suite pass. Downloaded both prior receipts, verified outer SHA256 and ZIP CRC: 69 Debian source sets, 222 files, exact 181 binary/source rows; 15 OCR trees, nine native core gitlinks accounted for, five test gitlinks not fetched. These receipts are not the complete source archives. Exact candidate CI and final distribution/physical/independent gate remain required; no release or new deferral. [Evidence](ASTRA-AUDIT-RC1-FINAL-GATE-RESOLUTION.md#devel-27b-reviewed-scanner-finding-and-verified-receipts-2026-12-09).

**Devel 27 — OCR notice regression and private scan diagnostics (2026-12-09).** Exact base `cfdd2d221c17342756ab9b35b1f4677710a5c7d1`: 1/5 workflows, 6/11 jobs, 1035 pytest, Android and dependency/security analysis pass. Four builds failed on a transcription error in the zlib notice's pinned Git identity; actual notice and exact upstream blob match. Debian and OCR source collection jobs succeeded on the prior recorded inventory; only compact receipts retained. Candidate corrects the identity, checks all 11 actual native notice blobs and their exact inclusion in the signed OCR pack, and adds aggregate-only Gitleaks diagnostics (history/tree both exit 1 on base). No scanner exemptions, release, Astra request or additional deferral. Two isolated Python diagnostic tests and independent recomputation of 11 actual notice Git hashes pass; integrated candidate CI required. [Evidence](ASTRA-AUDIT-RC1-FINAL-GATE-RESOLUTION.md#devel-27-ocr-notice-regression-and-private-scan-diagnostics-2026-12-09).

**Audit final Astra — 2026-12-09.** Base `1b1bc5d` verte (5/5 workflows, 9/9 jobs, 973 pytest), NO-GO indépendant pour gel : G01/G03 P1 métier, G04 P1 distribution, G02/G05 P2, aucun P0 identifié. Les quatre défauts API/SQLite et les deux lacunes du vérificateur Android sont reproduits sur la base. Correctifs candidats : garde monotone pour matériel, séparation texte/opérations, révision d'éditeur, descriptions offline et politique Android épinglée. [Rapport](ASTRA-AUDIT-RC1-FINAL-GATE.md) / [résolution et preuves](ASTRA-AUDIT-RC1-FINAL-GATE-RESOLUTION.md). CI exacte et contrôle différentiel requis; obligations LGPL/sources, textes d'occurrence/historique, langues, signatures et recette physique restent ouverts. Aucun report supplémentaire ni publication.

**Devel 20 — CI initiale `44c27b7` : 4/5 workflows, 8/9 jobs, 972 pytest verts.** [Windows](https://github.com/Cheetah350/KidOnTrack/actions/runs/48333417158/job/148407798572) échoue avant compilation sur le SHA256 de la notice MIT. Reproduction locale avec `core.autocrlf=true` : checkout CRLF exactement égal à la conversion du blob LF amont, empreinte différente. Correctif `.gitattributes` : `/licenses/** -text`, sans modifier les octets du blob ni les vérifications. Nouveau test de checkout Git; 35 pytest ciblés verts. Les kits AMD64/ARM64 et le contrôle de notices de l'APK debug ont réussi sur `44c27b7`; Windows et CI du correctif restent requis. Aucun changement de code applicatif, de dépendance, de signature ou de périmètre.

**Devel 20 : L19-01 correctif candidat.** Notice MIT exacte `http_ece` v1.2.1, vérification du code installé en CI et inclusion Linux/Windows. Provenance, hashes, inventaires APK et Windows, limites des obligations de sources correspondantes et preuves restantes : [dossier de clôture](RC1-CLOSURE-DEVEL20.md). Aucun certificat juridique ni autorisation de distribution.

**Qualification Q1 (2026-12-06).** AndroidJUnitRunner `androidx.test:runner:1.6.2` est ajouté à `androidTestImplementation` uniquement, pour exécuter les quatre contrats instrumentés sur le runner hébergé. Version documentée par [AndroidX Test](https://developer.android.com/jetpack/androidx/releases/test#runner_162), usage conforme au [runner AndroidJUnitRunner](https://developer.android.com/reference/androidx/test/runner/AndroidJUnitRunner). Aucune dépendance de production ajoutée intentionnellement; l'inventaire exact des artefacts de distribution doit le confirmer. Test APK non distribué; dépendances transitives de test à inventorier et auditer séparément. Pas de licence du produit modifiée ni de preuve de publication.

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

## F02 — verification of statutory date facts (2026-12-05)

The full articles of the normative acts were retrieved via Refli's reproduction of Belgian legislation (not the school PDF layout). The authoritative references are:

- A0: [28 February 2025, NUMAC 2025001959](https://refli.be/fr/lex/2025001959), Moniteur belge 12 March 2025, p.34353, art.3 (last day 3 July 2026).
- A1: [17 October 2025, NUMAC 2025008011](https://refli.be/fr/lex/2025008011), Moniteur belge 29 October 2025, p.82507, arts.3–5; [Gallilex 53760](https://gallilex.cfwb.be/textes-normatifs/53760).
- A2: [4 September 2026, NUMAC 2026006579](https://refli.be/fr/lex/2026006579), Moniteur belge 14 September 2026, p.49894, arts.3–5; [Gallilex 54173](https://gallilex.cfwb.be/textes-normatifs/54173).
- A3: [4 September 2026, NUMAC 2026006583](https://refli.be/fr/lex/2026006583), Moniteur belge 14 September 2026, p.49896, arts.3–5; [Gallilex 54174](https://gallilex.cfwb.be/textes-normatifs/54174).

Use art.4 of each act for compulsory schools, not the distinct academy calendar. The product treats the civil weekend following each multi-day Friday-ending break as part of the continuous family holiday interval, as in the ministry's [school calendar](https://www.enseignement.be/calendrier-scolaire). The 2027–28 winter break begins 27 December, not the academy's 25 December. The 2026 community celebration and 2028 Armistice fall on a weekend and are retained as civil commemorations, not extra weekdays off: their factual dates appear in art.5 and in the published calendars (also [WBE](https://www.wbe.be/vie-a-lecole/calendrier-scolaire/) for 2026). Summer is derived from the day after the last school day to the day before the next first school day (art.3), clipped to the existing coverage; no future dates extrapolated. The spring intervals already cover Ascension 2027 and 2029. Locally authorized school-specific exceptions are distinct from these defaults.

| Existing civil start | Existing civil end | Normative reference / derivation |
|---|---|---|
| 2026-08-01 | 2026-08-23 | A0/A1 art.3 (clipped) |
| 2026-09-27 | 2026-09-27 | A1 art.5 + WBE (Sunday) |
| 2026-10-19 | 2026-11-01 | A1 art.4.1; Friday 2026-10-30 + weekend |
| 2026-11-02 | 2026-11-02 | A1 art.4.2 |
| 2026-11-11 | 2026-11-11 | A1 art.4.3 |
| 2026-12-21 | 2027-01-03 | A1 art.4.4; Friday 2027-01-01 + weekend |
| 2027-02-09 | 2027-02-09 | A1 art.4.5 |
| 2027-02-22 | 2027-03-07 | A1 art.4.6; Friday 2027-03-05 + weekend |
| 2027-03-29 | 2027-03-29 | A1 art.4.7 |
| 2027-04-26 | 2027-05-09 | A1 art.4.8; Friday 2027-05-07 + weekend |
| 2027-05-17 | 2027-05-17 | A1 art.4.9 |
| 2027-07-03 | 2027-08-29 | A1/A2 art.3 |
| 2027-09-27 | 2027-09-27 | A2 art.4.1 |
| 2027-10-25 | 2027-11-07 | A2 art.4.2; Friday 2027-11-05 + weekend |
| 2027-11-11 | 2027-11-11 | A2 art.4.3 |
| 2027-12-27 | 2028-01-09 | A2 art.4.4; Friday 2028-01-07 + weekend |
| 2028-02-28 | 2028-03-12 | A2 art.4.5; Friday 2028-03-10 + weekend |
| 2028-04-17 | 2028-04-17 | A2 art.4.6 |
| 2028-05-01 | 2028-05-14 | A2 art.4.7; Friday 2028-05-12 + weekend |
| 2028-05-25 | 2028-05-25 | A2 art.4.8 |
| 2028-06-05 | 2028-06-05 | A2 art.4.9 |
| 2028-07-08 | 2028-08-27 | A2/A3 art.3 |
| 2028-09-27 | 2028-09-27 | A3 art.4.1 |
| 2028-10-23 | 2028-11-05 | A3 art.4.2; Friday 2028-11-03 + weekend |
| 2028-11-11 | 2028-11-11 | A3 art.5.3 (Saturday) |
| 2028-12-25 | 2029-01-07 | A3 art.4.3; Friday 2029-01-05 + weekend |
| 2029-02-13 | 2029-02-13 | A3 art.4.4 |
| 2029-02-26 | 2029-03-11 | A3 art.4.5; Friday 2029-03-09 + weekend |
| 2029-04-02 | 2029-04-02 | A3 art.4.6 |
| 2029-04-30 | 2029-05-13 | A3 art.4.7; Friday 2029-05-11 + weekend |
| 2029-05-21 | 2029-05-21 | A3 art.4.8 |
| 2029-07-07 | 2029-07-31 | A3 art.3 (clipped) |

All 32 stored pairs were compared in order with the independently reconstructed ranges using a targeted JavaScript equality check; 32/32 match. No calendar data changed. The previous scan found no tracked original calendar PDF. Article XI.172 §2 of the Belgian Code of Economic Law ([2014 insertion act](https://etaamb.openjustice.be/fr/loi-du-19-avril-2014_n2014011298)) excludes official acts from copyright; these are factual dates derived independently from the normative texts, not a licensed copy of a protected website/database or graphical PDF. This resolves the requested documentary date-provenance check using a legal text reproduction; the official host pages themselves were not directly retrieved. It is not a blanket legal opinion or a grant of rights over other FWB materials. Preserve the existing functionality and no redistribution of the PDFs.


## Owner decision on residual exposure (2026-12-05)

The owner explicitly accepts the residual risk that an obsolete GitHub commit object may still expose the personal email previously removed from the reachable history. F01 is accepted for the source-visibility decision, not technically erased. Preserve the sanitized history and private future commit identity; no further purge or history rewrite requested. This acceptance does not itself authorize a change of repository visibility or distribution of release packages.

## Devel 19 — exact Devel 18 baseline runtime inventory (2026-12-09)

Reviewed artifacts of `b5391c4056ba20fd40da93e8a3e7b7ebb33eef51` (five workflows/nine jobs green), not the Devel 19 candidate. Downloaded and verified archive SHA256 before reading `python.json`, `debian.tsv`, `image-id.txt` and the application notice tar:

| Architecture | Inventory artifact | ZIP SHA256 | Image ID |
|---|---|---|---|
| AMD64 | [16285597110](https://github.com/Cheetah350/KidOnTrack/actions/runs/48307755094/artifacts/16285597110) | `4fd62981ae07efb6aa74b40788f5731d3ef30a29de36513f1e1a6c2ad79be42a` | `sha256:873508dcc6b2ffa14ba919ef945edb064afe4f0a40a05a5b57833f250f4120d0` |
| ARM64 | [16285687008](https://github.com/Cheetah350/KidOnTrack/actions/runs/48307754494/artifacts/16285687008) | `faaada09f2a9519a27eefeadc0c377827a41aee9ceb7aea497c24edca9173aae` | `sha256:b8e15f098d6ce22b43fbec9a1081df754decdb2f8ca2cc91858358b1521d88e3` |

Each inventory lists 38 Python distributions and 97 Debian packages. The application notice tar contains the project license, third-party notices, icon attribution, OCR direct notices and dependency lock. For 37 of the 38 distributions at least one notice file is enumerated. **Open P1 release qualification issue L19-01:** `http_ece` 1.2.1 declares MIT but its installed distribution inventory lists zero notice files and zero declared License-File entries on both architectures. This is a demonstrable metadata/notice-evidence gap, not proof that no copy of the notice exists anywhere in the image. [Exact PyPI version](https://pypi.org/project/http-ece/1.2.1/) and [upstream](https://github.com/web-push-libs/encrypted-content-encoding) identify the project; retrieve the exact upstream release notice and verify it against the pinned source distribution, include the required copyright/license notice in actual distribution packages, and test the resulting notice inventory. Direct retrieval of the tagged source was unavailable in the local environment. No substitute or invented license text added.

Also present: certifi 2026.11.20, py-vapid 1.9.6, pywebpush 2.5.0 (MPL-2.0 metadata); verify applicable corresponding-source and notice obligations for the exact distributed versions, not just classifier names. Windows `zeroconf` LGPL distribution is separate from the server Docker inventory: baseline Windows CI did not retain installer artifacts, so actual package notice and replacement/relinking compliance remain open. Android resolved package notices, OS/OCR corresponding source and actual signed release materials remain gates. Baseline ARM64 install kit is a development artifact, not cleared for distribution. No production key or release authorization. Reconcile all inventories to the eventual exact release candidate.

## Windows frozen distribution candidate — 2026-12-09

**Devel 21 — Windows distribution qualification (2026-12-09).** Base `b6ddabb`: 5/5 workflows, 9/9 jobs, 987 pytest; security zero medium/high Bandit findings, Gitleaks history/tree PASS. Candidate makes zeroconf separately replaceable via PyInstaller source collection, records actual archive contents and payload hashes, stages checksum-pinned corresponding source and requires original/replacement/restored runtime probes on both Windows roles. Seven local synthetic tests PASS; actual Windows build/probe and complete component attribution/license review pending. No new runtime dependency, no production key, no release authorization.

The official PyPI release lists zeroconf 0.154.0 as LGPL-2.1-or-later; its source distribution has SHA256 `830315497af9bbd75924c2218cd3b64f0bde0e808ee316aabb5d9288836c0c43` and PyPI publishing provenance for upstream commit `7c44d724dc5334a643072ddbd6d6274085273723`. The source archive is downloaded only on the build runner and checked before staging. The exact wheel-to-source correspondence and all incorporated native and transitive components still require review; the pinned source checksum is not an independent reproducible-build result. Frozen inventory uses the actual CArchive/PYZ and base_library.zip, plus SHA256 of each companion file. Build metadata attribution is explicitly candidate-only, with unmapped roots retained. See [replacement procedure](INSTALL-WINDOWS.md#replaceable-windows-dns-sd-library-lgpl). Final signed artifact inspection and other LGPL/MPL/Debian/OCR sources, attribution and native distribution terms remain open.

## Native Windows evidence and installer gate — 2026-12-09

On `5dbc378`, both Windows frozen companion executables passed actual archive inspection, corresponding source checksum staging, replacement and original-restored probes in both attempts. The second exact-SHA run passed full WebView2 lifecycle, migration and independent per-user installer acceptance. [First attempt](https://github.com/Cheetah350/KidOnTrack/actions/runs/48380775287/job/148577855859) / [successful retry](https://github.com/Cheetah350/KidOnTrack/actions/runs/48380775287/job/148583857465). New candidate preflight requires matching frozen evidence/source at installer compilation; 8 local synthetic helper tests passed, native integration pending. The complete exact binary-to-source attribution and corresponding source obligations across all components, legal review and production-signed artifact checks remain open. No certification or distribution authorization.

## Devel 23 — MPL source staging and Debian identity (2026-12-09)

The exact `9d1ed44` Windows job passed both actual frozen library replacement probes, role preflight, parent association, WebView2 migration and both unsigned installer acceptance steps. The new candidate stages two source archives into each Linux kit and each Windows publish tree, pins resolved versions at packaging, checks the upstream SHA256 and rechecks during acceptance/preflight. Build-host-only HTTPS, no source execution or extraction, no runtime dependency.

| Component | Version | Source / evidence | SHA256 |
|---|---|---|---|
| certifi | 2026.11.20 | [PyPI sdist](https://pypi.org/project/certifi/2026.11.20/); MPL-2.0; PyPI reports publish attestation for upstream bf6a4859116b0cba96673893e394298bbe529b1f | af1cb240a8133f105aa52684a3a3258339d7f2fd0bd4e2812698ff5cf5588c4e |
| pywebpush | 2.5.0 | [PyPI sdist](https://pypi.org/project/pywebpush/2.5.0/); PyPI reports source publish attestation for upstream 7c2e75fcd6e1b9b8dc75d09cbc06373fae09c184; wheel provenance commit differs, so source/actual installed files require comparison | 8260f8e42d70ed95a3bd00527ffcb43b5b3df8983a4a48b059fe29b06dc3d92c |
| py-vapid | 1.9.6 | [PyPI release](https://pypi.org/project/py-vapid/1.9.6/) lists MPL-2.0 and only a pure-Python wheel, no sdist or provenance. Exact upstream source tag lookup failed. Review actual wheel's preferred-form source and build/source correspondence; do not substitute a different version or claim closure. | Wheel only: 06d775951016f63f0d0d6dd8babd333fc2f831f0769fd5db2e1ec8cfbbccc70f |

Metadata/checksums reviewed from the respective PyPI release-file records on 2026-12-09; not a local download or independently verified attestation. Local staging tests use synthetic bytes, not upstream archives. Native CI download and package verification required. The source archives do not prove exact wheel-to-source equivalence. Debian inventory now retains the actual binary package, version, architecture, source package and source version from dpkg in `debian-source.tsv`, also included in the kit checksums. This is a source retrieval index, not the Debian corresponding source itself. Resolve all exact required Debian sources and build scripts, Python native libraries, remaining MPL, OCR/WASM/models and other third-party notice/source obligations before publication; final legal/owner review remains. No production key or distribution authorization.

## Devel 24 — exact base and package-byte verification (2026-12-09)

On `c56ba54` both Linux kits and both Windows roles successfully staged the certifi/pywebpush pinned sdists, verified in kit acceptance and installer preflight. PyPI records pywebpush sdist publishing commit `7c2e75fcd6e1b9b8dc75d09cbc06373fae09c184` and wheel publishing commit `fdc93ec447244647d6393e46ec2cd1a274e4900f`. [GitHub compare](https://github.com/web-push-libs/pywebpush/compare/7c2e75fcd6e1b9b8dc75d09cbc06373fae09c184...fdc93ec447244647d6393e46ec2cd1a274e4900f) reports one commit ahead and only a publishing workflow change; no package source changes. The wheel SHA256 is `b5f5d45024223a04e73fe17f7a8e62540f35bbcc62b49e64d0a1080ff2dc26f2` ([PyPI](https://pypi.org/project/pywebpush/2.5.0/)). The new candidate compares actual installed package data and code with the previously pinned sdists and the exact `py_vapid-1.9.6-py2.py3-none-any.whl` (SHA256 `06d775951016f63f0d0d6dd8babd333fc2f831f0769fd5db2e1ec8cfbbccc70f`). Py-vapid wheel staged unchanged in each Linux kit and Windows publish tree. New receipts record archive digests, matched package-relative file hashes and sdist-only omitted entries. Linux receipts come from actual image contents, checked again after import; Windows receipts are installed build environment inputs, not frozen-bytecode identity. Generated __pycache__/*.pyc excluded from comparison; metadata, launchers, external/native dependencies, full preferred form for modification and build scripts not covered by this check. Ten isolated comparator tests passed; actual source and install correspondence pending candidate CI. Debian source identity index still not source provision; OCR/WASM/models, native distribution terms and all remaining corresponding sources must be resolved. Retain all historical evidence; no legal or publication clearance.

## Devel 25 — distribution correspondence

Exact `9be9756` Linux AMD64/ARM64 installed-byte correspondence of certifi, pywebpush and py-vapid passed including after kit import. Windows build inputs and native LGPL replacement/preflight/installers passed. Security Gitleaks failure remains a publication blocker; reviewed probable public SHA256 false positive and narrow candidate exception, see [resolution](ASTRA-AUDIT-RC1-FINAL-GATE-RESOLUTION.md#devel-25-distribution-correspondence-and-same-instant-reminders-2026-12-09).

The new candidate adds source-set retrieval/verification on an explicitly configured authenticated Debian build host (see INSTALL-RC1.md), exact image source plan and documentation/copyright archive, and rechecks the plan after installation. No actual Debian source set download claimed. Before distribution retain complete corresponding source sets for each image architecture, including required build scripts and authenticated repository provenance; source index/copyright alone is insufficient. New Windows PYZ code/data comparisons bind the staged three pure-Python MPL packages to actual collected modules; final native CI required. No proof for other bundled DLLs or native extensions, complete py-vapid source/build provenance or all native runtime terms. OCR source versions and exact core blobs documented in [OCR source plan](OCR-SOURCE-PROVENANCE.md); actual npm inputs and candidate notices captured at build, missing notice candidates remain explicit. Source reproducibility and required native submodule licenses/notices and sources still need review and provision. No publication authorization.

## Devel 26 — actual source delivery

The complete upstream Python tree for py-vapid 1.9.6 is now retained in `licenses/sources/py-vapid-1.9.6-upstream.tar.gz` (17 original Git blobs, commit e6a361e9f91c696b11b7cc58a152eb2d7f85e6e5). Packaging compares the actual wheel package to that source and preserves both. Eleven exact OCR upstream notices are also retained and appended during vendoring. Actual candidate CI required. The exact base Debian inventories resolve to 69 source/version pairs shared by both architectures. One-shot jobs retrieve actual source sets and archives and report success/failure; CI receipts are not durable source delivery. Full archive retention and remaining native/SDK/Unicode and runtime obligations still gate distribution. See [evidence](ASTRA-AUDIT-RC1-FINAL-GATE-RESOLUTION.md#devel-26-source-delivery-and-real-acquisition-2026-12-09).
