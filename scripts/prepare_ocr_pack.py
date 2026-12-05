"""Stage optional OCR bytes before independently signing the small core shell.

The signed core includes ocr-index.kot; the separate, immutable native pack
is not admitted at cold start and is verified per asset before use.
"""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import tempfile

HEADER = 'KOT-OCR-INDEX-1'
INDEX = 'ocr-index.kot'
MAX_FILE = 8 * 1024 * 1024
MAX_TOTAL = 96 * 1024 * 1024
MAX_FILES = 64
MAX_INDEX = 64 * 1024
REQUIRED = {
    'tesseract.min.js', 'worker.min.js', 'pdf/pdf.min.mjs', 'pdf/pdf.worker.min.mjs',
    'core/tesseract-core.wasm', 'core/tesseract-core.wasm.js',
    'licenses/dependency-lock.json',
    *(f'lang/{lang}.traineddata.gz' for lang in ('eng', 'fra', 'nld', 'deu')),
    *(f'licenses/{pkg}.txt' for pkg in ('tesseract.js', 'tesseract.js-core', 'pdfjs-dist',
        '@tesseract.js-data_eng', '@tesseract.js-data_fra', '@tesseract.js-data_nld', '@tesseract.js-data_deu')),
}


def allowed(name):
    return len(name) <= 256 and (name in REQUIRED or re.fullmatch(r'core/tesseract-core(?:-[a-z0-9]+){1,4}\.wasm(?:\.js)?', name) is not None)


def index_bytes(entries):
    ordered = sorted(entries)
    if len(ordered) > MAX_FILES or (ordered and not REQUIRED.issubset({name for name, _, _ in ordered})):
        raise ValueError('Incomplete OCR inventory')
    seen = set()
    total = 0
    lines = [HEADER, str(len(ordered))]
    for name, size, digest in ordered:
        if (not allowed(name) or name in seen or type(size) is not int or not 1 <= size <= MAX_FILE
                or not re.fullmatch(r'[a-f0-9]{64}', digest)):
            raise ValueError('Invalid OCR inventory')
        seen.add(name)
        total += size
        if total > MAX_TOTAL:
            raise ValueError('OCR pack too large')
        lines.append(f'{size} {digest} {name}')
    return ('\n'.join(lines) + '\n').encode('ascii')


def read_file(path, maximum=MAX_FILE):
    if path.is_symlink() or not path.is_file():
        raise ValueError('Expected regular OCR file')
    with path.open('rb') as stream:
        raw = stream.read(maximum + 1)
    if not 1 <= len(raw) <= maximum:
        raise ValueError('Invalid OCR file size')
    return raw


def prepare(static_root, destination, *, expected_lock=None):
    root = Path(static_root).resolve(strict=True)
    lock = read_file(Path(expected_lock) if expected_lock is not None else Path(__file__).parent / 'ocr' / 'package-lock.json')
    source = root / 'vendor' / 'tesseract'
    if (root / 'vendor').is_symlink() or source.is_symlink() or not source.is_dir():
        raise ValueError('Missing or redirected vendored OCR tree')
    index = root / INDEX
    if index.is_symlink() or not index.is_file():
        raise ValueError('Missing core OCR index placeholder')
    destination = Path(destination)
    destination = destination.parent.resolve(strict=True) / destination.name
    if destination.is_relative_to(root) or os.path.lexists(destination):
        raise ValueError('Use a new pack destination outside the static tree')
    stage = Path(tempfile.mkdtemp(prefix='.kot-ocr-', dir=destination.parent))
    temp_index = None
    published = False
    try:
        entries = []
        total = 0
        for directory, dirs, files in os.walk(source, followlinks=False):
            directory = Path(directory)
            if any((directory / name).is_symlink() for name in dirs):
                raise ValueError('Redirected OCR directory')
            for name in files:
                path = directory / name
                relative = path.relative_to(source).as_posix()
                if not allowed(relative) or len(entries) >= MAX_FILES:
                    raise ValueError('Unexpected OCR file')
                raw = read_file(path, min(MAX_FILE, MAX_TOTAL-total))
                if relative == 'licenses/dependency-lock.json' and raw != lock:
                    raise ValueError('Unexpected OCR dependency lock')
                total += len(raw)
                entries.append((relative, len(raw), hashlib.sha256(raw).hexdigest()))
                target = stage / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(raw)
        if not entries:
            raise ValueError('Empty OCR pack')
        raw_index = index_bytes(entries)
        fd, name = tempfile.mkstemp(prefix='.ocr-index-', dir=root)
        temp_index = Path(name)
        with os.fdopen(fd, 'wb') as stream:
            stream.write(raw_index)
        # Preserve readable static resource permissions for a non-root server.
        temp_index.chmod(0o644)
        if os.path.lexists(destination):
            raise ValueError('Destination already exists')
        stage.rename(destination)
        published = True
        os.replace(temp_index, index)
        return raw_index
    except BaseException:
        if published:
            shutil.rmtree(destination)
        raise
    finally:
        if stage.exists():
            shutil.rmtree(stage)
        if temp_index is not None:
            temp_index.unlink(missing_ok=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--static-root', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    try:
        result = prepare(args.static_root, args.output)
    except (OSError, ValueError):
        p.exit(2, 'OCR pack preparation refused; check the pinned vendor tree and destination.\n')
    print('OCR index SHA-256:', hashlib.sha256(result).hexdigest())


if __name__ == '__main__':
    main()
