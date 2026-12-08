#!/usr/bin/env bash
# Inspect a built RC1 runtime filesystem with no network or data mounts.
set -euo pipefail
image_id=$(docker image inspect --format '{{.Id}}' "$1")
out=$2
mkdir -p "$out"
printf '%s\n' "$image_id" > "$out/image-id.txt"
docker run --rm --network none -i "$image_id" python - < scripts/audit-python-licenses.py > "$out/python.json"
docker run --rm --network none "$image_id" dpkg-query -W '-f=${binary:Package}\t${Version}\t${Architecture}\n' > "$out/debian.tsv"
docker run --rm --network none "$image_id" tar -C /app -cf - LICENSE THIRD-PARTY-NOTICES.md kidontrack/static/icons/LICENSE.txt kidontrack/static/vendor/tesseract/licenses > "$out/application-notices.tar"
