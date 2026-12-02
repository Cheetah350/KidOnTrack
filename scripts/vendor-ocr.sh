#!/usr/bin/env bash
set -euo pipefail
out="$(realpath -m "${1:-kidontrack/static/vendor/tesseract}")"
source_dir="$(cd "$(dirname "$0")" && pwd)"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp "$source_dir"/ocr/package{,-lock}.json "$tmp/"
cd "$tmp"
npm ci --omit=optional --ignore-scripts --no-audit --no-fund
mkdir -p "$out/core" "$out/lang" "$out/licenses" "$out/pdf"
cp node_modules/tesseract.js/dist/{tesseract.min.js,worker.min.js} "$out/"
cp node_modules/tesseract.js-core/*.wasm* "$out/core/"
cp node_modules/pdfjs-dist/legacy/build/{pdf.min.mjs,pdf.worker.min.mjs} "$out/pdf/"
for lang in eng fra nld deu; do
  f=$(find "node_modules/@tesseract.js-data/$lang" -path '*best_int*' -name "$lang.traineddata.gz" -print -quit)
  if [[ -z "$f" ]]; then f=$(find "node_modules/@tesseract.js-data/$lang" -name "$lang.traineddata.gz" -print -quit); fi
  test -n "$f"; cp "$f" "$out/lang/"
done
for pkg in tesseract.js tesseract.js-core pdfjs-dist @tesseract.js-data/eng @tesseract.js-data/fra @tesseract.js-data/nld @tesseract.js-data/deu; do
  find "node_modules/$pkg" -maxdepth 1 -iname 'license*' -type f -exec cp '{}' "$out/licenses/${pkg//\//_}.txt" \;
done
cp package-lock.json "$out/licenses/dependency-lock.json"
