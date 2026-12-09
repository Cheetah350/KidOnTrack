#!/usr/bin/env bash
# Retrieve actual public source trees on a trusted build host; never build/run them.
set -euo pipefail
root=$(cd "$(dirname "$0")/.." && pwd)
out=$(realpath -m "$1")
mkdir -p "$out/receipts"
mkdir "$out/ocr-sources" # Refuse stale or partially collected archives.
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
export GIT_CONFIG_NOSYSTEM=1 GIT_CONFIG_GLOBAL=/dev/null GIT_TERMINAL_PROMPT=0
git_safe() { timeout 300 git -c protocol.file.allow=never -c protocol.ext.allow=never -c credential.helper= "$@"; }
receipt="$out/receipts/ocr-source-archives.tsv"
printf 'name\tupstream\tcommit\ttree\tbytes\tsha256\tstatus\n' > "$receipt"
: > "$out/receipts/ocr-gitlinks.tsv"
status=0
while read -r name upstream revision; do
    echo "Collecting $name at $revision"
    checkout="$work/$name.git"
    archive="$out/ocr-sources/$name.tar.gz"
    if git_safe init --bare -q "$checkout" && \
       git_safe --git-dir="$checkout" fetch --depth=1 --no-tags "$upstream" "$revision" && \
       test "$(git_safe --git-dir="$checkout" rev-parse 'FETCH_HEAD^{commit}')" = "$revision" && \
       git_safe --git-dir="$checkout" archive --format=tar.gz --prefix="$name/" "$revision" > "$archive"; then
        tree=$(git_safe --git-dir="$checkout" rev-parse "$revision^{tree}")
        git_safe --git-dir="$checkout" ls-tree -r "$revision" | awk -v name="$name" '$1=="160000" {print name "\t" $0}' >> "$out/receipts/ocr-gitlinks.tsv"
        printf '%s\t%s\t%s\t%s\t%s\t%s\tverified-fetch\n' "$name" "$upstream" "$revision" "$tree" "$(stat -c%s "$archive")" "$(sha256sum "$archive" | cut -d' ' -f1)" >> "$receipt"
    else
        rm -f -- "$archive"
        printf '%s\t%s\t%s\t-\t0\t-\tfailed\n' "$name" "$upstream" "$revision" >> "$receipt"
        status=1
    fi
    rm -rf -- "$checkout"
done < "$root/scripts/ocr/source-repositories.tsv"
printf 'OCR upstream source archive retrieval: %s\n' "$([[ $status == 0 ]] && echo PASS || echo PARTIAL)"
if [[ $status == 0 ]]; then
    python3 "$root/scripts/verify_distribution_sources.py" ocr "$out" > "$out/receipts/ocr-retention.json"
fi
exit "$status"
