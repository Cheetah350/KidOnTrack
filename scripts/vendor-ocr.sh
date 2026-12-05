#!/usr/bin/env bash
set -euo pipefail
out="$(realpath -m "${1:-kidontrack/static/vendor/tesseract}")"
source_dir="$(cd "$(dirname "$0")" && pwd)"
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp "$source_dir"/ocr/package{,-lock}.json "$tmp/"
cd "$tmp"
npm ci --omit=optional --ignore-scripts --no-audit --no-fund
stage="$tmp/vendor"
mkdir -p "$stage/core" "$stage/lang" "$stage/licenses" "$stage/pdf"
cp node_modules/tesseract.js/dist/{tesseract.min.js,worker.min.js} "$stage/"
cp node_modules/tesseract.js-core/*.wasm* "$stage/core/"
cp node_modules/pdfjs-dist/legacy/build/{pdf.min.mjs,pdf.worker.min.mjs} "$stage/pdf/"
node "$source_dir/ocr/model-notices.cjs" "$tmp/node_modules" "$stage"
cp package-lock.json "$stage/licenses/dependency-lock.json"
# Publish only after every model and required notice has passed provenance checks.
mkdir -p "$out"
cp -a "$stage/." "$out/"
