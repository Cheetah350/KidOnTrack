#!/usr/bin/env bash
# The example private address is only a certificate identity. All traffic stays
# on loopback inside a disposable network namespace. No host files or ports.
set -euo pipefail
docker run --rm --network none --cap-drop=ALL --security-opt no-new-privileges:true \
  --memory=256m --env MYROUTINE_ORIGIN=https://192.168.10.8:8443 \
  --env MYROUTINE_SECURE_COOKIE=true "$1" sh -ec '
    test "$(id -u)" = 10001
    python -m kidontrack.local_https init >/dev/null
    python -m kidontrack.local_https serve &
    pid=$!
    trap "kill $pid || true" EXIT
    for attempt in $(seq 1 30); do
        if python -m kidontrack.local_https check 2>/dev/null; then
            echo "Private TLS with IP verification and application health: PASS"
            exit 0
        fi
        kill -0 "$pid"
        sleep 1
    done
    python -m kidontrack.local_https check
'
