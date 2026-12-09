#!/usr/bin/env bash
# First-time setup only, on an authorized isolated Linux AMD64 or ARM64 test host.
set -euo pipefail
cd -- "$(dirname -- "$0")"
umask 077
die() { printf '%s\n' "$*" >&2; exit 1; }
case "$(uname -m)" in
  x86_64) arch=amd64 ;;
  aarch64|arm64) arch=arm64 ;;
  *) die 'This kit requires 64-bit AMD64 or ARM64 Linux.' ;;
esac
image=kidontrack:0.9.0-rc1
archive="kidontrack-v0.9RC1-$arch.tar"
[[ -f "$archive" ]] || die 'This installation kit does not match your host architecture.'
[[ "$(uname -s)" == Linux ]] || die 'Linux required.'
[[ "$(id -u)" == 0 ]] || die 'Run with sudo: sudo bash setup.sh'
[[ -t 0 ]] || die 'Run interactively in a terminal.'
command -v docker >/dev/null || die 'Docker is required.'
docker info >/dev/null 2>&1 || die 'Docker is not running or accessible.'
if docker compose version >/dev/null 2>&1; then compose=(docker compose); elif command -v docker-compose >/dev/null; then compose=(docker-compose); else die 'Docker Compose is required.'; fi
[[ ! -e .env && ! -L .env && ! -e data && ! -L data ]] || die 'Existing .env or data found. Use the migration/manual guide; nothing changed.'
if docker container inspect kidontrack >/dev/null 2>&1; then die 'Existing KidOnTrack container found. Nothing changed.'; fi
sha256sum -c SHA256SUMS
printf '%s\n' 'KidOnTrack v0.9RC1 — fresh installation only.' 'Configure your private HTTPS reverse proxy/VPN to 127.0.0.1:8088 before continuing.'
read -r -p 'Exact private HTTPS origin (no trailing slash): ' origin
[[ "$origin" =~ ^https://[A-Za-z0-9][A-Za-z0-9.-]*(:[0-9]{1,5})?$ ]] || die 'Invalid origin. Use a DNS hostname and optional port, no path or credentials.'
read -r -p 'Type YES to initialize a new local data directory and parent account: ' approval
[[ "$approval" == YES ]] || die 'Cancelled; nothing changed.'
docker load -i "$archive"
[[ "$(docker image inspect -f '{{.Architecture}}/{{.Os}}' "$image")" == "$arch/linux" ]] || die 'Image architecture mismatch.'
[[ "$(docker image inspect -f '{{.Id}}' "$image")" == "$(cat IMAGE-ID.txt)" ]] || die 'Loaded image identity mismatch.'
[[ "$(docker image inspect -f '{{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")" == "$(cat COMMIT.txt)" ]] || die 'Loaded image revision mismatch.'
# Environment variables must not override this fresh installation's safe defaults.
unset MYROUTINE_BIND MYROUTINE_PORT MYROUTINE_SECURE_COOKIE MYROUTINE_ORIGIN KOT_CALENDAR_ENCRYPTION_KEY KOT_GOOGLE_CLIENT_ID KOT_GOOGLE_CLIENT_SECRET KOT_MICROSOFT_CLIENT_ID KOT_MICROSOFT_CLIENT_SECRET KOT_VAPID_SUBJECT COMPOSE_FILE COMPOSE_ENV_FILES COMPOSE_PROJECT_NAME
(set -o noclobber; printf 'MYROUTINE_BIND=127.0.0.1\nMYROUTINE_PORT=8088\nMYROUTINE_SECURE_COOKIE=true\nMYROUTINE_ORIGIN=%s\n' "$origin" > .env)
mkdir -m 700 data
chown 10001:10001 data
"${compose[@]}" config --quiet
"${compose[@]}" run --rm --no-deps kidontrack python -m kidontrack.cli init-admin --username admin --name Parent
"${compose[@]}" up -d --no-build
"${compose[@]}" ps
printf 'Open %s in your browser. Sign in as admin.\n' "$origin"
printf '%s\n' 'If setup fails after creating data, preserve the folder and use the manual guide. Do not delete it or re-run the helper blindly.'
