# Third-party notices

Android QR scanning uses [ZXing Core 3.5.3](https://github.com/zxing/zxing/tree/zxing-3.5.3/core), Copyright ZXing authors, under the [Apache License 2.0](https://www.apache.org/licenses/LICENSE-2.0). The offline decoder runs on device. The APK notice inventory includes this dependency.

**Post-Astra checkpoint (2026-12-05).** Five independent findings (A1/A3/A4 P1; A2/A5 P2) have correction candidates in four commits through `cdcd13c80b0d0ddff750eafa8ad78e2e6228318d`. 160 targeted local assertions pass (112 added); real npm vendoring, native SDK/physical acceptance and remaining RC1 gates still open. See [independent audit](docs/ASTRA-AUDIT-RC1.md) and [resolution/evidence](docs/ASTRA-AUDIT-RC1-RESOLUTION.md). No CI or release authorized.

**OCR model notices (A4).** The four `@tesseract.js-data/*@1.0.0` integerized Best models are checked against the pinned [Naptha tessdata tree](https://github.com/naptha/tessdata/tree/806cd9adc8c6e8abc11c782db1818c990576bebc/4.0.0_best_int) and its [Tessdata Best submodule](https://github.com/tesseract-ocr/tessdata_best/tree/e9f15884bc503cf905c8a1dbbc9cb14458152628). The original Apache-2.0 texts are retained verbatim in `scripts/ocr/licenses/`; model-specific generated notices include provenance and exact SHA-256. npm wrapper MIT metadata does not establish model licensing. Actual vendoring, transitive notices and built artifact acceptance remain open.

**Android development dependency (2026-12-03):** `org.bouncycastle:bcprov-jdk15to18:1.87` is declared in Gradle for lightweight Ed25519 verification. [Maven Central](https://central.sonatype.com/artifact/org.bouncycastle/bcprov-jdk15to18), [upstream MIT-style license](https://www.bouncycastle.org/about/license/). Retain exact JAR license/notice and audit embedded/transitive components before distribution. The exact dependency has not been restored or built; isolated JVM contracts used 1.80 only. No APK distribution authorized.


**Windows signed-shell integration (2026-12-04):** `windows/Verification` declares BouncyCastle.Cryptography 2.7.0 and is now referenced by the native Windows client source. No built release artifact has been validated. [Official package](https://www.nuget.org/packages/BouncyCastle.Cryptography/2.7.0) and [upstream release](https://www.bouncycastle.org/download/bouncy-castle-c/) identify the regular Bouncy Castle/MIT-style license; the package also identifies modified Bzip2 Apache-2.0 material. Restore, exact transitive inventory, notices, license texts, security audit and compiled acceptance are pending before redistribution. The existing pinned verifier becomes a client runtime dependency; binary distribution is blocked until the exact dependency and licenses are validated.

KidOnTrack project code is licensed under AGPL-3.0-only (see LICENSE). This does not change the licenses of independently licensed components, assets, fonts, libraries or tools.

- Font Awesome Free icons: CC BY 4.0; fonts: SIL OFL 1.1; code: MIT. See [retained upstream notice](kidontrack/static/icons/LICENSE.txt).
- Python dependencies: see requirements.txt and requirements-validated.txt for the dependency inventory. Retain the exact installed distribution metadata and license texts in distribution packages. The `http_ece` 1.2.1 installed metadata may omit the upstream MIT notice; retain the [separate upstream notice](licenses/http_ece-1.2.1.txt) (Martin Thomson, 2015) in the container and Windows distribution.
- Browser OCR/PDF dependencies: see scripts/ocr/package-lock.json; scripts/vendor-ocr.sh retains upstream license files with the generated resources. Verify all redistributed OCR model and PDF assets against their upstream terms.
- Android Gradle dependencies, Apple SDK/frameworks, Windows .NET and WebView2 components: see the native project files. Follow applicable upstream redistribution terms; preserve third-party notices and avoid claiming AGPL ownership of those components.
- Optional external data: observe provider-specific data licenses and attribution (e.g. OpenHolidays and Open-Meteo). No third-party data service is required for the local core.

This inventory is not a completed dependency license compliance audit. Before releasing binaries, verify the resolved dependency licenses, all redistribution rights, notices, build instructions and the Corresponding Source for the exact release, including changes to copyleft dependencies where required. Do not distribute unsigned or unvalidated artifacts as a final release.

## RC1 source inventory and distribution gates

This is a source-level review, not certification of a built release. The following packages and versions are declared in the RC1 manifests. A package's declared license does not necessarily cover every file bundled inside its binary.

| Component | Declared version | License / review scope |
|---|---|---|
| Tesseract.js | 6.0.1 | Apache-2.0; preserve upstream license and applicable notices |
| Tesseract.js-core | 6.1.2 | Apache-2.0 for project source; audit licenses of libraries compiled into each distributed WASM binary |
| PDF.js (pdfjs-dist) | 6.5.438 | Apache-2.0; preserve applicable bundled dependency notices |
| @tesseract.js-data/deu, eng, fra, nld | 1.0.0 each | npm package metadata declares MIT; separately verify the actual traineddata files and retain their upstream model license |
| Remaining OCR/PDF npm dependencies | see scripts/ocr/package-lock.json | lockfile declares MIT, Apache-2.0 or BSD-2-Clause; confirm which code is incorporated into the shipped assets |
| Python runtime | see requirements.txt and requirements-validated.txt | collect the exact resolved package licenses, including native dependencies in wheels |
| Android | androidx.webkit 1.13.0; JUnit 4.13.2 for tests | distinguish runtime, test and build dependencies; inspect resolved artifacts and notices |
| Windows | Microsoft.Web.WebView2 1.0.4370.26; PyInstaller 6.22.3 and tzdata 2026.6 in build requirements | verify applicable redistributable terms, frozen Python components and .NET runtime notices |
| Container bases | exact Node and Python image digests in Dockerfile | base-image OS, runtime packages and corresponding-source obligations must be reviewed separately |

The Tesseract language data distributed by Project Naptha includes integerized Tesseract models; the upstream Tesseract model repositories identify their data as Apache-2.0. Do not rely on the npm wrapper's MIT metadata alone. Identify the selected model variant, exact file hashes and license for each language. See [Project Naptha data provenance](https://github.com/naptha/tessdata/blob/gh-pages/README.md), [Tesseract tessdata](https://github.com/tesseract-ocr/tessdata), [Tesseract.js core](https://github.com/naptha/tesseract.js-core) and [PDF.js](https://github.com/mozilla/pdf.js).

The current OCR vendoring script copies top-level license files for the seven direct npm packages when present; this does not establish that all NOTICE files, compiled-in library notices and upstream model terms are retained. Before distributing an image or installation package, inventory the actual copied files, collect missing notices and license texts, and ensure the build fails if required notices are absent. Review the equivalent obligations for native and frozen desktop artifacts. Test this on each final artifact, not only on source manifests.

### Optional data and network services

- [OpenHolidays API terms](https://www.openholidaysapi.org/en/faq/): processed data is under ODbL; retain attribution and assess obligations for redistributed databases. Separately verify provenance and redistribution terms of embedded official school-calendar snapshots.
- [Open-Meteo](https://open-meteo.com/en/pricing): weather data is CC BY 4.0; the hosted free API has non-commercial-use conditions distinct from the data license. Keep attribution and do not imply that commercial access to that endpoint is unrestricted.
- Calendar integrations and push providers have separate service terms. Their use is optional and does not change the license of KidOnTrack source.

Before public source publication, verify rights to the actual tracked assets and embedded datasets and scan all reachable Git history. Before distributing binaries or container images, additionally complete the artifact-level audit above. These checks are pending until their evidence is recorded against the exact release commit.

## Detailed RC1 review

See [RC1 license audit](docs/LICENSE-AUDIT.md) for the source-level evidence, Python direct dependency licenses, school-calendar provenance, native distribution terms and remaining gates. Use `scripts/audit-python-licenses.py` against actual build artifacts to collect installed Python metadata. This review does not certify third-party redistribution rights or approve publication.

## Windows opt-in LAN discovery (development)

`zeroconf==0.154.0` is declared in the Windows build requirements, not the NAS/Docker runtime. The optional source-based foreground host publisher may use the same separately installed dependency on compatible Linux/NAS/Pi hosts; it is not included in the main image. [Upstream](https://pypi.org/project/zeroconf/0.154.0/) identifies LGPL-2.1-or-later. Before distributing a frozen Windows artifact, audit the exact wheel and transitive dependencies, retain copyright/license notices, provide required corresponding source and a compliant replacement/relinking mechanism for the LGPL component. Do not claim Windows binary distribution clearance until these obligations are satisfied. No third-party code is relicensed under AGPL.

Windows RC1 distribution candidate: the zeroconf 0.154.0 source distribution (LGPL-2.1-or-later) is staged with each Windows role under `licenses/sources/zeroconf-0.154.0.tar.gz`, SHA256 `830315497af9bbd75924c2218cd3b64f0bde0e808ee316aabb5d9288836c0c43` ([PyPI release](https://pypi.org/project/zeroconf/0.154.0/)). The native discovery library remains separately replaceable; see [Windows replacement procedure](docs/INSTALL-WINDOWS.md#replaceable-windows-dns-sd-library-lgpl). Retain applicable license texts and copyright notices. No restriction on modification of this LGPL component or reverse engineering for debugging such modifications is imposed by KidOnTrack. Actual packaging CI, exact component attribution and final distribution review remain required.

Linux kits and Windows development publish trees are prepared with the exact certifi and pywebpush source distributions (MPL-2.0) under `licenses/sources/`; the candidate additionally retains the checksum-pinned pure-Python py-vapid wheel, which contains available package source files. Keep these files and original notices accessible to recipients and preserve the package correspondence receipts described in [license audit](docs/LICENSE-AUDIT.md). This does not substitute for providing any missing preferred-form source/build scripts or clearing all third-party distribution obligations. No change of third-party license or authorization to distribute.

**Devel 26:** `licenses/sources/py-vapid-1.9.6-upstream.tar.gz` retains the 17-file upstream Python tree including MPL license and build files. Eleven actual upstream OCR notice texts are retained verbatim in `scripts/ocr/licenses/native/` and appended to existing packaged notices. See [OCR provenance](docs/OCR-SOURCE-PROVENANCE.md) and [license audit](docs/LICENSE-AUDIT.md) for precise identities and remaining obligations. No claim of complete corresponding source delivery or clearance.
