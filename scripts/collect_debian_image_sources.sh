#!/usr/bin/env bash
# Explicit build-host acquisition for the exact distributed Debian versions.
# Uses only a disposable copy of the pinned runtime base, no host apt changes.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
inventory=$(realpath "$1")
out=$(realpath -m "$2")
mkdir -p "$out/receipts"
mkdir "$out/debian-sources" # Do not accept preexisting unauthenticated source sets.
for phase in current snapshot; do
    [[ ! -e "$out/receipts/debian-$phase.json" && ! -L "$out/receipts/debian-$phase.json" ]]
done
base=$(awk '/^FROM python:.*@sha256:.* AS runtime$/ {print $2}' "$root/Dockerfile")
[[ "$base" =~ ^python:[a-zA-Z0-9.-]+@sha256:[a-f0-9]{64}$ ]]
docker run --rm -i --platform linux/amd64 --user 0:0 \
    -v "$root/scripts:/scripts:ro" -v "$inventory:/inventory.tsv:ro" -v "$out:/work" "$base" bash -s <<'INSIDE'
set -euo pipefail
umask 022
cp /etc/apt/sources.list.d/debian.sources /work/receipts/debian-base.sources
cat > /etc/apt/apt.conf.d/99-kot-source-only <<'APT'
Dir::Etc::sourcelist "/work/receipts/debian-active.sources";
Dir::Etc::sourceparts "-";
Acquire::Retries "1";
Acquire::https::Timeout "30";
Acquire::AllowInsecureRepositories "false";
Acquire::AllowDowngradeToInsecureRepositories "false";
APT::Get::AllowUnauthenticated "false";
APT
cat > /work/receipts/debian-current.sources <<'CURRENT'
Types: deb-src
URIs: https://deb.debian.org/debian
Suites: bookworm bookworm-updates
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg

Types: deb-src
URIs: https://deb.debian.org/debian-security
Suites: bookworm-security
Components: main
Signed-By: /usr/share/keyrings/debian-archive-keyring.gpg
CURRENT
collect() {
    local phase=$1
    cp "/work/receipts/debian-$phase.sources" /work/receipts/debian-active.sources || return 1
    rm -f /var/lib/apt/lists/*_InRelease /var/lib/apt/lists/*_Release /var/lib/apt/lists/*_Sources* || return 1
    apt-get update -o APT::Update::Error-Mode=any || return 1
    mkdir -p "/work/receipts/debian-$phase-metadata" || return 1
    cp /var/lib/apt/lists/*_InRelease "/work/receipts/debian-$phase-metadata/" || return 1
    # Record every actual signed metadata file, including its nonzero size.
    (cd "/work/receipts/debian-$phase-metadata" && for name in *_InRelease; do
        test -s "$name" || exit 1
        digest=$(sha256sum "$name") || exit 1
        bytes=$(stat -c%s "$name") || exit 1
        printf '%s %s %s\n' "${digest%% *}" "$bytes" "$name"
    done) > "/work/receipts/debian-$phase-metadata.sha256" || return 1
    mkdir -p "/work/source-indexes/$phase" || return 1
    cp /var/lib/apt/lists/*_Sources* "/work/source-indexes/$phase/" || return 1
    (cd /var/lib/apt/lists && sha256sum *_Sources*) > "/work/receipts/debian-$phase-source-indexes.sha256" || return 1
    python /scripts/debian_sources.py /inventory.tsv --collect /work/debian-sources --keep-going > "/work/receipts/debian-$phase.json"
}
if collect current; then
    echo 'All exact Debian source sets retrieved through authenticated current indexes.'
    exit 0
fi
# If an exact installed version has aged out, use only the immutable snapshot
# references embedded by the upstream base-image builder. Signature and TLS
# verification remain mandatory; Valid-Until is inapplicable to this fixed archive.
python - <<'PY'
from pathlib import Path
import re
source = Path('/work/receipts/debian-base.sources').read_text()
rows = []
for paragraph in re.split(r'\n\s*\n', source):
    if not paragraph.strip():
        continue
    snapshot = re.search(r'^#\s+https?://snapshot\.debian\.org/archive/(debian(?:-security)?)/(\d{8}T\d{6}Z)/?$', paragraph, re.M)
    suites = re.search(r'^Suites:\s+(bookworm(?:-updates|-security)?(?: bookworm(?:-updates|-security)?)*)$', paragraph, re.M)
    if not snapshot or not suites:
        raise SystemExit('Exact base snapshot reference unavailable; no guessed version or insecure fallback')
    rows.append('Types: deb-src\nURIs: https://snapshot.debian.org/archive/' + snapshot[1] + '/' + snapshot[2] +
                '/\nSuites: ' + suites[1] + '\nComponents: main\nSigned-By: /usr/share/keyrings/debian-archive-keyring.gpg\nCheck-Valid-Until: no\n')
if not rows:
    raise SystemExit('No exact base snapshot source configured')
Path('/work/receipts/debian-snapshot.sources').write_text('\n'.join(rows))
PY
collect snapshot
echo 'All exact Debian source sets retrieved or retained from the current authenticated pass.'
INSIDE
python3 "$root/scripts/verify_distribution_sources.py" debian "$out" --inventory "$inventory" > "$out/receipts/debian-retention.json"
