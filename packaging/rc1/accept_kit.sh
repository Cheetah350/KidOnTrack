#!/usr/bin/env bash
# First-time installation using the archive, ONLY on disposable hosted CI.
set -euo pipefail
[[ "${RUNNER_ENVIRONMENT:-}" == github-hosted && "${RUNNER_OS:-}" == Linux ]]
cd "$(dirname "$0")/../.."
archive=$1
work=$(mktemp -d)
trap 'docker rm -f kidontrack >/dev/null 2>&1 || true; sudo rm -rf -- "$work"' EXIT
unzip -q "$archive" -d "$work"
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
docker exec kidontrack python -c 'from kidontrack import db; c=db.connect(); assert c.execute("SELECT COUNT(*) FROM users WHERE username=? AND role=?",("admin","parent")).fetchone()[0]==1'
docker restart kidontrack
for i in $(seq 1 60); do
    if curl -fsS http://127.0.0.1:8088/api/health > /dev/null; then break; fi
    sleep 1
done
docker exec kidontrack python -c 'from kidontrack import db; assert db.connect().execute("SELECT COUNT(*) FROM users").fetchone()[0]==1'
echo 'Fresh kit, exact image identity, memory limit and restart: PASS'
