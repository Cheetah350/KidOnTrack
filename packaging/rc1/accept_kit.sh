#!/usr/bin/env bash
# First-time installation using the archive, ONLY on disposable hosted CI.
set -euo pipefail
[[ "${RUNNER_ENVIRONMENT:-}" == github-hosted && "${RUNNER_OS:-}" == Linux ]]
cd "$(dirname "$0")/../.."
archive=$1
work=$(mktemp -d)
auth=$(mktemp -d)
trap 'docker rm -f kidontrack >/dev/null 2>&1 || true; sudo rm -rf -- "$work"; rm -rf -- "$auth"' EXIT
trap 'echo "::error::Installation acceptance failed at accept_kit.sh line $LINENO"' ERR
umask 077
case "$(uname -m)" in x86_64) arch=amd64 ;; aarch64|arm64) arch=arm64 ;; *) exit 2 ;; esac
commit=$(git rev-parse HEAD)
test "$commit" = "$GITHUB_SHA"
# Ephemeral CI fixture only. Never upload the key or treat this as release trust.
openssl genpkey -algorithm ED25519 -out "$auth/fixture.pem"
openssl pkey -in "$auth/fixture.pem" -pubout -out "$auth/public.pem"
pin=$(python3 packaging/rc1/kit_auth.py fingerprint --public-key "$auth/public.pem")
python3 packaging/rc1/kit_auth.py sign --archive "$archive" --signature "$auth/kit.sig.json" --commit "$commit" --arch "$arch" --private-key "$auth/fixture.pem"
python3 packaging/rc1/kit_auth.py verify --archive "$archive" --signature "$auth/kit.sig.json" --commit "$commit" --arch "$arch" --public-key "$auth/public.pem" --expected-key-sha256 "$pin"
echo 'Exact kit detached Ed25519 fixture verification: PASS (not production trust)'
# Inspect both installers without installing privileged packages on the runner.
python3 packaging/linux/build_deb.py --kit "$archive" --arch "$arch" --commit "$commit" \
    --revision "$GITHUB_RUN_NUMBER" --ci --output "$auth/kidontrack.deb"
test "$(dpkg-deb -f "$auth/kidontrack.deb" Architecture)" = "$arch"
dpkg-deb -x "$auth/kidontrack.deb" "$auth/deb"
test -x "$auth/deb/usr/bin/kidontrack-install"
test -x "$auth/deb/usr/lib/kidontrack/manage"
(cd "$auth/deb/usr/share/kidontrack/kit" && sha256sum --quiet -c SHA256SUMS)
echo "Debian package content: PASS ($arch)"
if [[ "$arch" == amd64 ]]; then
    # Test fixture only. Production builds require an independently verified digest.
    python3 packaging/synology/build_spk.py --kit "$archive" --commit "$commit" \
        --kit-sha256 "$(sha256sum "$archive" | cut -d' ' -f1)" --output "$auth/kidontrack.spk"
    tar -xf "$auth/kidontrack.spk" -C "$auth" package.tgz scripts/start-stop-status
    test -x "$auth/scripts/start-stop-status"
    mkdir "$auth/dsm"
    tar -xzf "$auth/package.tgz" -C "$auth/dsm"
    (cd "$auth/dsm" && sha256sum --quiet -c SHA256SUMS)
    # Only retain the verified SPK, never the temporary signing key or test state.
    folder="${RUNNER_TEMP:?}/synology-test"
    mkdir -m 700 "$folder"
    install -m 600 "$auth/kidontrack.spk" "$folder/KidOnTrack-RC1-DSM7-x64-test.spk"
    cmp "$auth/kidontrack.spk" "$folder/KidOnTrack-RC1-DSM7-x64-test.spk"
    (cd "$folder" && sha256sum KidOnTrack-RC1-DSM7-x64-test.spk > SHA256SUMS)
    echo 'DSM package content: PASS (no DSM execution)'
fi
bash packaging/rc1/check_private_https.sh kidontrack:0.9.0-rc1
rm -rf -- "$auth"
unzip -q "$archive" -d "$work"
python3 scripts/stage_mpl_sources.py verify "$work/licenses/sources"
python3 scripts/verify_mpl_runtime.py verify-wheel "$work/licenses/sources"
python3 scripts/stage_vapid_source.py "$work/licenses/sources"
docker image rm kidontrack:0.9.0-rc1
python3 packaging/rc1/test_setup.py "$work"
for i in $(seq 1 60); do
    if curl -fsS http://127.0.0.1:8088/api/health > "$work/health.json"; then break; fi
    sleep 1
done
python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); assert d["status"]=="ok" and d["version"]=="0.9.0-rc1"' "$work/health.json"
test "$(docker inspect -f '{{.HostConfig.Memory}}' kidontrack)" = 268435456
test "$(docker inspect -f '{{.State.OOMKilled}}' kidontrack)" = false
test "$(docker inspect -f '{{.Image}}' kidontrack)" = "$(cat "$work/IMAGE-ID.txt")"
# Independently recheck installed image contents against the staged source bytes.
chmod a+rX "$work/licenses/sources" "$work/licenses/sources/"*
docker run --rm --network none -i -v "$work/licenses/sources:/sources:ro" kidontrack:0.9.0-rc1 python - compare /sources < scripts/verify_mpl_runtime.py > "$work/mpl-runtime-recheck.json"
cmp "$work/licenses/mpl-runtime.json" "$work/mpl-runtime-recheck.json"
echo 'MPL package byte correspondence and source archive hashes: PASS'
docker run --rm --network none kidontrack:0.9.0-rc1 dpkg-query -W '-f=${binary:Package}\t${Version}\t${Architecture}\t${source:Package}\t${source:Version}\n' > "$work/debian-source-recheck.tsv"
cmp "$work/licenses/debian-source.tsv" "$work/debian-source-recheck.tsv"
python3 scripts/debian_sources.py "$work/debian-source-recheck.tsv" > "$work/debian-source-plan-recheck.json"
cmp "$work/licenses/debian-source-plan.json" "$work/debian-source-plan-recheck.json"
echo 'Exact Debian binary/source identity after kit import: PASS'
docker exec kidontrack python -c 'from kidontrack import db; c=db.connect(); assert c.execute("SELECT COUNT(*) FROM users WHERE username=? AND role=?",("admin","parent")).fetchone()[0]==1'
docker restart kidontrack
for i in $(seq 1 60); do
    if curl -fsS http://127.0.0.1:8088/api/health > /dev/null; then break; fi
    sleep 1
done
docker exec kidontrack python -c 'from kidontrack import db; assert db.connect().execute("SELECT COUNT(*) FROM users").fetchone()[0]==1'
echo 'Fresh kit, exact image identity, memory limit and restart: PASS'
