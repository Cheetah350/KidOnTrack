#!/usr/bin/env bash
# Verify only the candidate SPK. Never mount the kit signing directory.
set -euo pipefail
trap 'echo "::error::SPK acceptance failed at accept_native.sh line $LINENO"' ERR
test "$#" = 2
spk=$(mktemp -d)
trap 'rm -rf -- "$spk"' EXIT
tar -xf "$1" -C "$spk"
test -x "$spk/scripts/start-stop-status"
mkdir "$spk/target"
tar -xzf "$spk/package.tgz" -C "$spk/target"
(cd "$spk/target" && sha256sum --quiet -c SHA256SUMS)
test "$(cat "$spk/target/COMMIT.txt")" = "$2"
chmod -R a+rX "$spk"
docker run --rm --network none --user 10001:10001 --memory 256m --cap-drop=ALL \
    --security-opt no-new-privileges:true --read-only --tmpfs /tmp:rw,noexec,nosuid,nodev,size=64m,mode=1777 \
    -v "$spk:/spk:ro" -i kidontrack:0.9.0-rc1 python - <"$(dirname "$0")/accept_native.py"
