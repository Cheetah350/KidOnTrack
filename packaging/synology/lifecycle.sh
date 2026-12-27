#!/bin/bash
# DSM hooks and the installed, operator-invoked maintenance command.
set -euo pipefail
umask 077
export PATH=/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin
export LC_ALL=C
unset DOCKER_CONTEXT DOCKER_HOST DOCKER_TLS DOCKER_TLS_VERIFY DOCKER_CERT_PATH
die(){ printf '%s\n' "$1" >&2; exit 1; }
# Do not pass wizard secrets through to Docker or any helper.
code=${wizard_code:-}
repeat=${wizard_repeat:-}
unset wizard_code wizard_repeat
hook=${0##*/}
if [[ "$hook" == maintenance ]]; then
    pkg=$(dirname "$(readlink -f "$0")")
    volume=${pkg%/@appstore/KidOnTrack}
    hook=${1:-help}
else
    pkg=${SYNOPKG_PKGDEST:?}
    volume=${SYNOPKG_PKGDEST_VOL:-${pkg%/@appstore/KidOnTrack}}
fi
if [[ "$pkg" == /var/packages/KidOnTrack/target ]]; then
    pkg=$(readlink -f "$pkg")
fi
[[ "$volume" =~ ^/volume[0-9]+$ && "$pkg" == "$volume/@appstore/KidOnTrack" ]] || die 'Invalid DSM package path.'
[[ "$(id -u)" == 0 && "$(uname -m)" == x86_64 ]] || die 'Requires authorized DSM hooks on x86-64.'
root=$volume/@KidOnTrack
name=kidontrack-synology
tag=kidontrack:0.9.0-rc1
archive=kidontrack-v0.9RC1-amd64.tar
dock(){ docker --host unix:///var/run/docker.sock "$@"; }
validate_origin(){
    local origin=$1 host port label
    [[ "$origin" =~ ^https://([a-z0-9.-]+)(:([1-9][0-9]{0,4}))?$ ]] || die 'Use a lowercase HTTPS host without a path.'
    host=${BASH_REMATCH[1]}; port=${BASH_REMATCH[3]:-443}
    [[ "$origin" != *:443 && "$host" != localhost && ${#host} -le 253 && "$host" != *. && "$host" != .* && "$host" != *..* && "$port" -le 65535 ]] || die 'Invalid HTTPS origin.'
    local -a labels
    IFS=. read -ra labels <<< "$host"
    for label in "${labels[@]}"; do
        [[ "$label" =~ ^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$ ]] || die 'Invalid DNS label.'
    done
    if [[ "${labels[-1]}" =~ ^[0-9]+$ ]]; then
        [[ ${#labels[@]} == 4 ]] || die 'Invalid IPv4 address.'
        for label in "${labels[@]}"; do
            [[ "$label" =~ ^(0|[1-9][0-9]{0,2})$ && "$label" -le 255 ]] || die 'Invalid IPv4 address.'
        done
    fi
}
private_dir(){
    [[ ! -L "$1" && -d "$1" && "$(stat -c '%u:%g:%a' "$1")" == "$2:$2:700" ]] || die 'Unexpected permissions on private data.'
}
read_state(){
    private_dir "$root" 0
    [[ -f "$root/active" && ! -L "$root/active" ]] || die 'Expected an existing installation.'
    read -r origin instance image revision < "$root/active"
    validate_origin "$origin"
    [[ "$instance" =~ ^data(-[A-Za-z0-9]+)?$ && "$image" =~ ^sha256:[a-f0-9]{64}$ && "$revision" =~ ^[a-f0-9]{40}$ ]] || die 'Invalid installation state.'
    data=$root/$instance
    private_dir "$data" 10001
}
require_database(){
    if [[ -e "$data/myroutine.sqlite3" || -L "$data/myroutine.sqlite3" ]]; then
        [[ ! -L "$data/myroutine.sqlite3" && -f "$data/myroutine.sqlite3" && -s "$data/myroutine.sqlite3" ]] || die 'Invalid database.'
    else
        [[ ! -L "$data/.kot-setup" && -f "$data/.kot-setup" ]] || die 'Missing database. Restore a verified backup.'
    fi
}
activate(){
    local temp
    temp=$(mktemp "$root/.active-XXXXXXXX")
    printf '%s %s %s %s\n' "$origin" "${data##*/}" "$image" "$revision" > "$temp"
    mv -T "$temp" "$root/active"
}
check_image(){
    local identity
    identity=$(dock image inspect -f '{{.Id}} {{.Architecture}}/{{.Os}} {{index .Config.Labels "org.opencontainers.image.revision"}}' "$image")
    [[ "$identity" == "$image amd64/linux $revision" ]] || die 'Image does not match the RC1 kit.'
}
load_image(){
    local ref existing
    cd "$pkg"
    sha256sum -c SHA256SUMS >/dev/null || die 'Damaged package.'
    image=$(cat IMAGE-ID.txt); revision=$(cat COMMIT.txt)
    [[ "$image" =~ ^sha256:[a-f0-9]{64}$ && "$revision" =~ ^[a-f0-9]{40}$ ]] || die 'Malformed kit identity.'
    ref=kidontrack-synology:$revision
    existing=$(dock image ls -q --no-trunc --filter "reference=$ref")
    [[ -z "$existing" || "$existing" == "$image" ]] || die 'Conflicting image revision.'
    existing=$(dock image ls -q --no-trunc --filter "reference=$tag")
    if [[ -z "$existing" ]]; then
        dock image load -i "$pkg/$archive" >/dev/null
        check_image
        dock image tag "$image" "$ref"
        # Release only the temporary alias we just imported. Keep the image
        # under the revision tag, including after an upgrade or uninstall.
        [[ "$(dock image inspect -f '{{.Id}}' "$tag")" == "$image" ]] || die 'Unexpected image alias.'
        dock image rm --no-prune "$tag" >/dev/null
    elif [[ "$existing" == "$image" ]]; then
        check_image
        dock image tag "$image" "$ref"
    else
        die 'Another RC1 image already uses the import tag. Nothing replaced.'
    fi
}
container(){
    cid=$(dock container ls -a --no-trunc --filter "name=^/$name$" -q)
    if [[ -n "$cid" ]]; then
        [[ "$cid" =~ ^[0-9a-f]{64}$ && -f "$root/running" && ! -L "$root/running" && "$(cat "$root/running")" == "$cid" ]] || die 'Foreign container. Nothing changed.'
    fi
}
stopped(){
    container
    [[ -z "$cid" ]] || die 'Stop KidOnTrack in Package Center first.'
}
stop(){
    container
    if [[ -n "$cid" ]]; then
        dock stop -t 25 "$cid" >/dev/null
        for n in {1..15}; do
            container
            [[ -z "$cid" ]] && return 0
            sleep 1
        done
        die 'Container did not stop cleanly.'
    fi
}
options=(--pull=never --user 10001:10001 --memory 256m --memory-reservation 128m --cpu-shares 256 --cap-drop ALL --security-opt no-new-privileges:true
    --log-driver json-file --log-opt max-size=5m --log-opt max-file=3)
start(){
    container
    if [[ -n "$cid" ]]; then
        [[ "$(dock inspect -f '{{.State.Running}}' "$cid")" == true ]] || die 'Container not running.'
        return
    fi
    require_database
    check_image
    local record
    record=$(mktemp "$root/.running-XXXXXXXX")
    dock run -d --rm --name "$name" "${options[@]}" -p 127.0.0.1:8088:8080 \
        --mount "type=bind,src=$data,dst=/app/data" -e MYROUTINE_SECURE_COOKIE=true \
        -e "MYROUTINE_ORIGIN=$origin" "$image" > "$record"
    mv -T "$record" "$root/running"
    container
    [[ -n "$cid" ]] || die 'Container exited.'
    for n in {1..30}; do
        if dock exec "$cid" python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/api/health',timeout=2).close()" 2>/dev/null; then
            return
        fi
        sleep 1
    done
    stop
    die 'Startup failed. Data retained.'
}
admit_install(){
    origin=${wizard_origin:-}
    validate_origin "$origin"
    case "${wizard_reuse:-false}" in
      true|on|1)
        read_state
        [[ "$origin" == "$wizard_origin" ]] || die 'Stored HTTPS origin differs.'
        ;;
      false|off|0)
        [[ ! -e "$root" && ! -L "$root" ]] || die 'Existing data. Explicit reuse required.'
        [[ "${#code}" -ge 20 && "${#code}" -le 128 && "$code" =~ ^[[:graph:]]+$ && "$code" == "$repeat" ]] || die 'Codes must match, 20–128 ASCII characters without spaces.'
        ;;
      *) die 'Invalid reuse option.';;
    esac
    stopped
}
init_data(){
    mkdir -m 700 "$root"
    data=$root/data
    mkdir -m 700 "$data"
    printf '%s' "$code" | sha256sum | cut -d' ' -f1 > "$data/.kot-setup"
    chmod 600 "$data/.kot-setup"
    chown 10001:10001 "$data/.kot-setup" "$data"
    activate
}
migrate(){
    # Old directory is never a migration target. Switch the root-owned
    # pointer only after SQLite migration and integrity checks succeed.
    require_database
    local previous=$data
    data=$(mktemp -d "$root/data-XXXXXXXX")
    cp -a "$previous/." "$data/"
    chown 10001:10001 "$data"
    private_dir "$data" 10001
    dock run --rm --network none "${options[@]}" --mount "type=bind,src=$data,dst=/app/data" "$image" python -c '
from kidontrack import db
db.init()
with db.tx() as c:
    if c.execute("PRAGMA integrity_check").fetchall()[0][0] != "ok" or c.execute("PRAGMA foreign_key_check").fetchone():
        raise SystemExit(1)'
    activate
}
case "$hook" in
    postuninst) exit 0;;
    preinst|postinst|preuninst)
        [[ ${SYNOPKG_PKG_STATUS:-} != UPGRADE ]] || exit 0;;
esac
dock info >/dev/null
# DSM serializes lifecycle events. Interlock with manual maintenance too.
[[ ! -L "$volume/.KidOnTrack-spk.lock" ]] || die 'Invalid lock file.'
exec 9>>"$volume/.KidOnTrack-spk.lock"
flock -n 9 || die 'Another operation is in progress.'
case "$hook" in
    preinst) admit_install;;
    postinst)
        admit_install
        if [[ -d "$root" ]]; then
            previous=$image
            load_image
            if [[ "$previous" != "$image" ]]; then migrate; fi
        else
            load_image; init_data
        fi;;
    preupgrade|preuninst) read_state; stop;;
    postupgrade) read_state; stopped; load_image; migrate;;
    start-stop-status)
        read_state
        case "${1:-}" in
            start) start;;
            stop) stop;;
            status) container; [[ -n "$cid" ]] && [[ "$(dock inspect -f '{{.State.Running}}' "$cid")" == true ]] || exit 3;;
            *) exit 1;;
        esac;;
    setup-code)
        read_state; stopped; check_image
        dock run --rm -it --network none "${options[@]}" --mount "type=bind,src=$data,dst=/app/data" "$image" python -m kidontrack.cli setup-code;;
    restore)
        read_state; stopped; check_image
        [[ $# == 3 && "$3" == RESTORE && "$2" == /* && -f "$2" && ! -L "$2" && -s "$2" ]] || die 'Expected an absolute SQLite backup path and RESTORE.'
        stage=$(mktemp -d "$root/recovery-XXXXXXXX")
        cp -- "$2" "$stage/backup.sqlite3"
        chmod 600 "$stage/backup.sqlite3"
        chown 10001:10001 "$stage/backup.sqlite3" "$stage"
        data=$(mktemp -d "$root/data-XXXXXXXX")
        chown 10001:10001 "$data"
        dock run --rm --network none "${options[@]}" --mount "type=bind,src=$data,dst=/app/data" \
            --mount "type=bind,src=$stage,dst=/backup,readonly" "$image" python -m kidontrack.cli restore /backup/backup.sqlite3
        [[ -s "$data/myroutine.sqlite3" && ! -L "$data/myroutine.sqlite3" ]] || die 'Restore did not produce a database.'
        activate;;
    *) die 'Expected setup-code or restore.';;
esac
