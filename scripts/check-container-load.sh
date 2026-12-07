#!/usr/bin/env bash
set -euo pipefail
trap 'docker logs kot-ci || true; docker rm -f kot-ci || true' EXIT
docker run -d --name kot-ci --memory=256m -e MYROUTINE_SECURE_COOKIE=false --cap-drop=ALL --security-opt no-new-privileges:true -p 127.0.0.1:18777:8080 "$1"
for i in $(seq 1 60); do
  if curl -fsS http://127.0.0.1:18777/api/health > /tmp/kot-health.json; then break; fi
  sleep 1
done
python3 -c 'import json; d=json.load(open("/tmp/kot-health.json")); assert d["status"]=="ok"'
docker stats --no-stream kot-ci
test "$(docker inspect -f '{{.HostConfig.Memory}}' kot-ci)" = 268435456
docker exec kot-ci python -c 'import os; assert os.getuid()==10001'
python3 tests/container_load.py --container kot-ci --url http://127.0.0.1:18777 --report "$2"
test "$(docker inspect -f '{{.State.OOMKilled}}' kot-ci)" = false
test "$(docker inspect -f '{{.RestartCount}}' kot-ci)" = 0
