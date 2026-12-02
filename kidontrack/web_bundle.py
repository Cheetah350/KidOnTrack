"""Immutable public web-shell manifest; no family data or credentials."""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

STATIC = Path(__file__).parent / 'static'
MAX_BUNDLE_BYTES = 8 * 1024 * 1024


def resolve_asset(url):
    parsed = urlsplit(url)
    if parsed.scheme or parsed.netloc or parsed.fragment:
        raise ValueError('Non-local shell asset')
    if parsed.path == '/':
        path = STATIC / 'index.html'
    elif parsed.path == '/manifest.webmanifest':
        path = STATIC / 'manifest.webmanifest'
    elif parsed.path.startswith('/static/'):
        path = STATIC / parsed.path.removeprefix('/static/')
    else:
        raise ValueError('Invalid shell asset')
    path = path.resolve(strict=True)
    if not path.is_relative_to(STATIC.resolve()) or not path.is_file():
        raise ValueError('Invalid shell path')
    return path


@lru_cache(maxsize=1)
def bundle():
    paths = json.loads((STATIC / 'shell-assets.json').read_text(encoding='utf-8'))
    if len(paths) != len(set(paths)) or not 1 <= len(paths) <= 256:
        raise ValueError('Invalid shell inventory')
    entries = []
    total = 0
    for url in paths:
        data = resolve_asset(url).read_bytes()
        total += len(data)
        if total > MAX_BUNDLE_BYTES:
            raise ValueError('Shell exceeds size limit')
        entries.append({'url': url, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()})
    worker = (STATIC / 'sw.js').read_text(encoding='utf-8')
    content = {'protocol': 1, 'assets': entries, 'worker_sha256': hashlib.sha256(worker.encode()).hexdigest()}
    identity = hashlib.sha256(json.dumps(content, sort_keys=True, separators=(',', ':')).encode()).hexdigest()
    manifest = {**content, 'bundle_id': identity}
    return manifest, 'const BUNDLE_ID='+json.dumps(identity)+';\n'+worker
