#!/usr/bin/env bash
# Retrieve actual public source trees on a trusted build host; never build/run them.
set -euo pipefail
out=$(realpath -m "$1")
mkdir -p "$out/ocr-sources" "$out/receipts"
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
done <<'SOURCES'
tesseract-js https://github.com/naptha/tesseract.js.git 9d9b666ad5d253451857f4085763e2a9586e984f
tesseract-js-core https://github.com/naptha/tesseract.js-core.git 3d12e9b2d4e0e9e64bd0793e2c55b2d8f6404884
pdf-js https://github.com/mozilla/pdf.js.git 0a4153349dc473ba950fc17941c5ca7eda43c1de
giflib https://github.com/mirrorer/giflib.git fa37672085ce4b3d62c51627ab3c8cf2dda8009a
leptonica https://github.com/DanBloomberg/leptonica.git 4af068b56a9674da915debea4ed7e1b9885b17e8
libjpeg https://github.com/LuaDist/libjpeg.git 6c0fcb8ddee365e7abc4d332662b06900612e923
libpng https://github.com/pnggroup/libpng.git a37d4836519517bdce6cb9d956092321eca3e73b
libtiff https://github.com/libsdl-org/libtiff.git b51bb157123264e26d34c09cc673d213aea61fc7
libwebp https://github.com/webmproject/libwebp.git 20ef03ee351d4ff03fc5ff3ec4804a879d1b9d5c
openlibm https://github.com/JuliaMath/openlibm.git ae2d91698508701c83cab83714d42a1146dccf85
tesseract https://github.com/Balearica/tesseract.git 5a21eebeacd77dd181eec17317de7e3a20b7b9fb
zlib https://github.com/madler/zlib.git 21767c654d31d2dccdde4330529775c6c5fd5389
emscripten https://github.com/emscripten-core/emscripten.git 9eff02bc816c50ab0e3b70a3bd5b72a8dc2893a2
emsdk https://github.com/emscripten-core/emsdk.git 0329dbaa2593dcb6604caf38893f276b06cc04ef
tr46 https://github.com/jsdom/tr46.git a8009f9ce80ff5dbe71dd71e203afe4e4c878d28
SOURCES
printf 'OCR upstream source archive retrieval: %s\n' "$([[ $status == 0 ]] && echo PASS || echo PARTIAL)"
exit "$status"
