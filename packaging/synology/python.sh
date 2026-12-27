#!/bin/sh
set -eu
base=$(CDPATH='' cd -P -- "$(dirname "$0")" && pwd)
rt="$base/runtime"
export MALLOC_ARENA_MAX=2 PYTHONTZPATH="$rt/zoneinfo" SSL_CERT_FILE="$rt/ca-certificates.crt" SSL_CERT_DIR="$rt/empty" OPENSSL_CONF="$rt/openssl.cnf"
exec "$rt/bin/ld-linux-x86-64.so.2" --inhibit-cache --library-path "$rt/lib" \
    "$rt/bin/python3.13" -I -B "$@"
