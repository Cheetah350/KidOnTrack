#!/usr/bin/env bash
# Package the existing exact-commit Linux image; no build, install or publication.
set -euo pipefail
cd "$(dirname "$0")/../.."
arch=$1
out=$2
case "$arch" in amd64|arm64) ;; *) exit 2 ;; esac
[[ "$out" = /* && ! -e "$out" ]] || { echo 'Use a new absolute kit archive path.' >&2; exit 2; }
image=kidontrack:0.9.0-rc1
[[ "$(docker image inspect -f '{{.Architecture}}/{{.Os}}' "$image")" == "$arch/linux" ]]
# Accept only a clean tracked tree and bind archive bytes to the actual HEAD.
git diff --quiet HEAD --
sha=$(git rev-parse HEAD)
[[ "$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")" == "$sha" ]] || { echo 'Image revision does not match HEAD.' >&2; exit 1; }
kit=$(mktemp -d)
trap 'rm -rf -- "$kit"' EXIT
docker save -o "$kit/kidontrack-v0.9RC1-$arch.tar" "$image"
cp docker-compose.yml .env.example packaging/rc1/setup.sh packaging/rc1/START-HERE.txt "$kit/"
cp -r docs "$kit/docs"
cp README.md README.fr.md CHANGELOG.md AGENTS.md LICENSE THIRD-PARTY-NOTICES.md "$kit/"
cp -r licenses "$kit/"
# Build-time only: verify resolved versions and source bytes for two reviewed MPL components.
docker run --rm --network none "$image" python -c 'from importlib.metadata import version; assert version("certifi")=="2026.11.20" and version("pywebpush")=="2.5.0"'
python3 scripts/stage_mpl_sources.py fetch "$kit/licenses/sources"
python3 scripts/verify_mpl_runtime.py fetch-wheel "$kit/licenses/sources"
python3 scripts/stage_vapid_source.py "$kit/licenses/sources"
chmod a+rX "$kit/licenses/sources" "$kit/licenses/sources/"*
# Compare actual installed package contents inside the exact image; no network.
docker run --rm --network none -i -v "$kit/licenses/sources:/sources:ro" "$image" python - compare /sources < scripts/verify_mpl_runtime.py > "$kit/licenses/mpl-runtime.json"
# Exact Debian binary-to-source identity from the image, not guessed source names.
docker run --rm --network none "$image" dpkg-query -W '-f=${binary:Package}\t${Version}\t${Architecture}\t${source:Package}\t${source:Version}\n' > "$kit/licenses/debian-source.tsv"
python3 scripts/debian_sources.py "$kit/licenses/debian-source.tsv" > "$kit/licenses/debian-source-plan.json"
docker run --rm --network none "$image" tar -C /usr/share/doc -cf - . > "$kit/licenses/debian-docs.tar"
mkdir -p "$kit/kidontrack/static/icons"
cp kidontrack/static/icons/LICENSE.txt "$kit/kidontrack/static/icons/"
# Source archive and exact image ID are evidence, not a signature.
git archive --format=zip --prefix=KidOnTrack/ "$sha" > "$kit/KidOnTrack-source.zip"
docker image inspect -f '{{.Id}}' "$image" > "$kit/IMAGE-ID.txt"
printf '%s\n' "$sha" > "$kit/COMMIT.txt"
(cd "$kit"
 sha256sum "kidontrack-v0.9RC1-$arch.tar" docker-compose.yml .env.example setup.sh LICENSE THIRD-PARTY-NOTICES.md licenses/http_ece-1.2.1.txt licenses/sources/certifi-2026.11.20.tar.gz licenses/sources/pywebpush-2.5.0.tar.gz licenses/sources/py_vapid-1.9.6-py2.py3-none-any.whl licenses/sources/py-vapid-1.9.6-upstream.tar.gz licenses/mpl-runtime.json licenses/debian-source.tsv licenses/debian-source-plan.json licenses/debian-docs.tar KidOnTrack-source.zip COMMIT.txt IMAGE-ID.txt > SHA256SUMS
 sha256sum -c SHA256SUMS
 bash -n setup.sh
 zip -qr -1 "$out" .)
unzip -tq "$out"
