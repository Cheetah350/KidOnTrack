# OCR/PDF — upstream source identity and outstanding distribution evidence

**Devel 28 — source retention gate (2026-12-09).** Exact base `39115c32`: 5/5 workflows, 9/9 required jobs, 1038 pytest, 34 languages/33,558 entries, 0 structural errors or review flags. Actual AMD64/ARM64 inventories independently downloaded and hash-checked; both byte-identical to the prior collection inventories (97 rows each, 181 distinct combined, 69 source/version pairs). Candidate retains actual Debian Sources indexes and rejects stale collection destinations, checks original download receipts, DSC/file hashes, index hashes, all pinned OCR archive bytes and nine core gitlinks; five other gitlinks remain unverified. Five targeted local pytest passed on restored exact base with candidate files. Real collection/recheck and exact candidate CI required; CI receipts alone remain insufficient for durable distribution, no production signature, semantic certification, independent closure or physical acceptance claimed. No new deferral or publication.

Reviewed upstream Git tags and trees on 2026-12-09. These are source identity references, not an assertion that the full binaries have been reproducibly built from them. The exact npm versions and SHA512 integrity remain in scripts/ocr/package-lock.json.

| Distributed component | Version | Upstream source commit |
|---|---|---|
| tesseract.js | 6.0.1 | [9d9b666](https://github.com/naptha/tesseract.js/tree/9d9b666ad5d253451857f4085763e2a9586e984f) (annotated tag v6.0.1) |
| tesseract.js-core | 6.1.2 | [3d12e9b](https://github.com/naptha/tesseract.js-core/tree/3d12e9b2d4e0e9e64bd0793e2c55b2d8f6404884) |
| pdfjs-dist | 6.5.438 | [0a41533](https://github.com/mozilla/pdf.js/tree/0a4153349dc473ba950fc17941c5ca7eda43c1de) |
| Four integerized Best language models | 1.0.0 wrappers | [Naptha](https://github.com/naptha/tessdata/tree/806cd9adc8c6e8abc11c782db1818c990576bebc) and [Tessdata Best](https://github.com/tesseract-ocr/tessdata_best/tree/e9f15884bc503cf905c8a1dbbc9cb14458152628), existing exact blob checks |

Core tag contains all eight WASM / wasm.js artifacts copied by KidOnTrack. New build check uses their exact Git blob identities and sizes in scripts/ocr/asset-evidence.cjs, in addition to npm integrity and actual shipped SHA256. The Git object SHA1 is provenance comparison, not a signature. The tesseract.js and PDF.js tags do not contain the distributed minified files at the npm paths; exact rebuild / toolchain correspondence is not established.

## Native submodules at the exact core commit

The following gitlinks are present in the complete upstream core tree and .gitmodules. Preserve exact source commits (including patches, build scripts and nested dependencies), original notices and applicable licenses; do not assume the core Apache-2.0 label covers all native components.

| Directory | Source repository | Commit |
|---|---|---|
| giflib | https://github.com/mirrorer/giflib | fa37672085ce4b3d62c51627ab3c8cf2dda8009a |
| leptonica | https://github.com/DanBloomberg/leptonica | 4af068b56a9674da915debea4ed7e1b9885b17e8 |
| libjpeg | https://github.com/LuaDist/libjpeg | 6c0fcb8ddee365e7abc4d332662b06900612e923 |
| libpng | https://github.com/glennrp/libpng | a37d4836519517bdce6cb9d956092321eca3e73b |
| libtiff | https://gitlab.com/libtiff/libtiff | b51bb157123264e26d34c09cc673d213aea61fc7 |
| libwebp | https://github.com/webmproject/libwebp | 20ef03ee351d4ff03fc5ff3ec4804a879d1b9d5c |
| openlibm | https://github.com/JuliaMath/openlibm | ae2d91698508701c83cab83714d42a1146dccf85 |
| tesseract | https://github.com/Balearica/tesseract | 5a21eebeacd77dd181eec17317de7e3a20b7b9fb |
| zlib | https://github.com/madler/zlib | 21767c654d31d2dccdde4330529775c6c5fd5389 |

[Core build-with-docker.sh](https://github.com/naptha/tesseract.js-core/blob/3d12e9b2d4e0e9e64bd0793e2c55b2d8f6404884/build-with-docker.sh) declares Emscripten SDK 3.1.38 (tag, not immutable image digest). [Build scripts](https://github.com/naptha/tesseract.js-core/blob/3d12e9b2d4e0e9e64bd0793e2c55b2d8f6404884/build.sh) and the exact native dependency trees must be reviewed with the SDK/runtime notices.

## Actual shipped evidence and remaining obligations

The generated tesseract.js notice contains the locked installed npm input inventory, candidate notices, missing-notice indicators and shipped asset hashes. Existing model-specific notices remain. The actual signed native pack contract checks the same assets against its signed index. The newly pinned core bytes still require CI confirmation. Installed npm inputs are not proof that each input is incorporated in the minified or WASM output; likewise a missing npm notice is not a finding of unlawful distribution. Resolve attribution from actual bundles/build, recover exact source and required notices for the native libraries and SDK, verify provenance of minified bundles, provide any required preferred-form source and build scripts, and retain the complete artifact/license evidence before publication. No source archive download, rebuild or legal clearance claimed here.

## Devel 26 — retained notices and acquisition

The exact base 4267bf7 validated all 16 shipped OCR assets. `scripts/ocr/licenses/native/` now contains actual upstream notice bytes for the nine pinned core libraries, the libwebp patent text, and the later first tr46 MIT text, explicitly identified in the generated notice. Model-specific Apache notices remain unchanged. `bash scripts/collect_ocr_sources.sh /path/to/controlled/source-output` retrieves actual archives of 15 pinned repositories on a trusted build host (never the family NAS), records commit/tree, SHA256, size and gitlinks, and exits nonzero on any retrieval failure. Preserve archives and receipts together. Nested gitlinks, SDK runtime, Unicode generated mapping data and exact binary/build correspondence still require review; retrieval is not a reproducible build or legal clearance. See [evidence](ASTRA-AUDIT-RC1-FINAL-GATE-RESOLUTION.md#devel-26-source-delivery-and-real-acquisition-2026-12-09).
