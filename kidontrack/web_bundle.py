"""Bounded public shell manifest shared by the server and release signer.

No signing key, network access or family data is used here.
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import re

STATIC = Path(__file__).parent / 'static'
MAX_BUNDLE_BYTES = 8 * 1024 * 1024
MAX_BYTES = MAX_BUNDLE_BYTES


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode('ascii')


def unique_json(data):
    def pairs(items):
        out = {}
        for key, value in items:
            if key in out:
                raise ValueError('Duplicate JSON key')
            out[key] = value
        return out
    return json.loads(data, object_pairs_hook=pairs)


def read_bounded(path, maximum):
    if maximum < 0 or not path.is_file():
        raise ValueError('Expected regular file')
    with path.open('rb') as stream:
        data = stream.read(maximum + 1)
    if len(data) > maximum:
        raise ValueError('File exceeds size limit')
    return data


def local_file(root, relative):
    path = root / relative
    # No redirected asset paths: do not read external files from candidate tree.
    current = root
    for part in Path(relative).parts:
        if part in ('..', '.', ''):
            raise ValueError('Invalid asset path')
        current = current / part
        if current.is_symlink():
            raise ValueError('Redirected asset path')
    if not path.resolve().is_relative_to(root):
        raise ValueError('Asset outside root')
    return path


def asset_path(url):
    # Match the native verifier grammar before signing, not only on export.
    if not isinstance(url, str) or len(url) > 1024 or not re.fullmatch(r'/[A-Za-z0-9_./?=&-]*', url) or url.startswith('//'):
        raise ValueError('Invalid native asset URL')
    path, sep, query = url.partition('?')
    if sep and (not query or '?' in query):
        raise ValueError('Invalid native asset query')
    if path in ('/', '/manifest.webmanifest'):
        if sep:
            raise ValueError('Unexpected native root query')
        return 'index.html' if path == '/' else 'manifest.webmanifest'
    if not path.startswith('/static/'):
        raise ValueError('Nonpublic asset URL')
    relative = path.removeprefix('/static/')
    if any(part in ('', '.', '..') for part in relative.split('/')):
        raise ValueError('Invalid asset path')
    return relative


def build_manifest(static_root):
    root = Path(static_root).resolve(strict=True)
    paths = unique_json(read_bounded(local_file(root, 'shell-assets.json'), 64 * 1024))
    if not isinstance(paths, list) or not 1 <= len(paths) <= 256:
        raise ValueError('Invalid shell inventory')
    entries, seen, files, total = [], set(), set(), 0
    for url in paths:
        relative = asset_path(url)
        if url in seen or relative in files:
            raise ValueError('Duplicate asset path')
        seen.add(url)
        files.add(relative)
        data = read_bounded(local_file(root, relative), MAX_BYTES - total)
        total += len(data)
        entries.append({'url': url, 'bytes': len(data), 'sha256': digest(data)})
    if '/' not in seen:
        raise ValueError('Missing shell root')
    worker = read_bounded(local_file(root, 'sw.js'), MAX_BYTES)
    worker_text = worker.decode('utf-8')
    if b'\r' in worker:
        raise ValueError('Worker must use LF line endings')
    content = {'protocol': 1, 'assets': entries, 'worker_sha256': digest(worker)}
    return {**content, 'bundle_id': digest(canonical(content))}, worker_text


def resolve_asset(url):
    root = STATIC.resolve(strict=True)
    path = local_file(root, asset_path(url))
    if not path.is_file():
        raise ValueError('Expected regular file')
    return path


@lru_cache(maxsize=1)
def bundle():
    manifest, worker = build_manifest(STATIC)
    return manifest, 'const BUNDLE_ID='+json.dumps(manifest['bundle_id'])+';\n'+worker
