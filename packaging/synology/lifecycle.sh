#!/bin/bash
# Every lifecycle hook runs as the dedicated DSM package account.
set -euo pipefail
umask 077
export PATH=/usr/bin:/bin:/usr/sbin:/sbin LC_ALL=C
die(){ printf '%s\n' "$1" >&2; exit 1; }
[[ "$EUID" -ne 0 ]] || die 'Use the DSM package account.'
hook=${0##*/}
code=${wizard_code:-}
repeat=${wizard_repeat:-}
origin=${wizard_origin:-auto}
reuse=${wizard_reuse:-false}
unset wizard_code wizard_repeat
case "$hook" in
    preinst|postinst)
        [[ ${SYNOPKG_PKG_STATUS:-} != UPGRADE ]] || exit 0
        [[ "$origin" == auto || "$origin" =~ ^https://[a-z0-9.-]+(:[1-9][0-9]{0,4})?$ ]] || die 'Private HTTPS origin required.'
        case "$reuse" in
            true|1|on) reuse=true; code=;;
            false|0|off)
                reuse=false
                # LC_ALL=C counts bytes. Count UTF-8 leading bytes before the
                # bundled Python interpreter validates the full Unicode value.
                chars=${code//[$'\x80'-$'\xbf']/}
                [[ ${#chars} -ge 12 && ${#chars} -le 128 && ${#code} -le 512 &&
                   "$code" != *[[:space:][:cntrl:]]* && "$code" == "$repeat" ]] ||
                    die 'Enter the same code twice. Use at least 12 characters without spaces.';;
            *) die 'Invalid reuse setting.';;
        esac
        [[ "$hook" != preinst ]] || exit 0;;
    postuninst) exit 0;;
    preupgrade|preuninst) hook=stop;;
    postupgrade) hook=migrate;;
    start-stop-status)
        case "${1:-}" in
            start|stop|status) hook=$1; shift;;
            *) exit 1;;
        esac;;
    maintenance)
        case "${1:-}" in
            setup-code|restore) hook=$1; shift;;
            *) die 'Expected setup-code or restore.';;
        esac;;
    *) die 'Unknown lifecycle hook.';;
esac
pkg=${SYNOPKG_PKGDEST:-/var/packages/KidOnTrack/target}
var=${SYNOPKG_PKGVAR:-/var/packages/KidOnTrack/var}
[[ "$pkg" == /* && "$var" == /* && -x "$pkg/python" && -d "$var" ]] || die 'Missing DSM package directories.'
cmd=(env -i PATH="$PATH" LANG=C.UTF-8 TZ=Europe/Brussels KOT_VOLUME="${SYNOPKG_PKGDEST_VOL:-}" "$pkg/python" "$pkg/service.py" "$var" "$hook")
if [[ "$hook" == postinst ]]; then
    # Shell builtin only. Never put the code on a process command line.
    printf '%s' "$code" | "${cmd[@]}" "$origin" "$reuse"
else
    exec "${cmd[@]}" "$@"
fi
