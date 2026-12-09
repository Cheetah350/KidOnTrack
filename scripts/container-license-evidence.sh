#!/usr/bin/env bash
# Inspect a built RC1 runtime filesystem with no network or data mounts.
set -euo pipefail
image_id=$(docker image inspect --format '{{.Id}}' "$1")
out=$2
mkdir -p "$out"
printf '%s\n' "$image_id" > "$out/image-id.txt"
docker run --rm --network none -i "$image_id" python - < scripts/audit-python-licenses.py > "$out/python.json"
docker run --rm --network none "$image_id" dpkg-query -W '-f=${binary:Package}\t${Version}\t${Architecture}\n' > "$out/debian.tsv"
docker run --rm --network none "$image_id" dpkg-query -W '-f=${binary:Package}\t${Version}\t${Architecture}\t${source:Package}\t${source:Version}\n' > "$out/debian-source.tsv"
python3 scripts/debian_sources.py "$out/debian-source.tsv" > "$out/debian-source-plan.json"
# Preserve the actual Debian documentation/copyright tree, including package aliases.
docker run --rm --network none "$image_id" tar -C /usr/share/doc -cf - . > "$out/debian-docs.tar"
# Compare actual image bytes, not just source or metadata.
expected=$(sha256sum licenses/http_ece-1.2.1.txt | cut -d' ' -f1)
actual=$(docker run --rm --network none "$image_id" sha256sum /app/licenses/http_ece-1.2.1.txt | cut -d' ' -f1)
test "$actual" = "$expected"
docker run --rm --network none -i "$image_id" python - /app/licenses/http_ece-1.2.1.txt < scripts/check-http-ece-notice.py > "$out/http-ece-provenance.json"
docker run --rm --network none "$image_id" tar -C /app -cf - LICENSE THIRD-PARTY-NOTICES.md licenses kidontrack/static/icons/LICENSE.txt kidontrack/static/vendor/tesseract/licenses > "$out/application-notices.tar"
