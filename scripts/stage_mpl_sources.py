"""Stage reviewed upstream source archives for RC1 distribution, not execution.

Only the two independently checksum-pinned sdists are covered here. The other
corresponding-source obligations remain in the release register.
"""
import argparse
import hashlib
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

SOURCES = {
    'certifi-2026.11.20.tar.gz': ('c/certifi', 'af1cb240a8133f105aa52684a3a3258339d7f2fd0bd4e2812698ff5cf5588c4e'),
    'pywebpush-2.5.0.tar.gz': ('p/pywebpush', '8260f8e42d70ed95a3bd00527ffcb43b5b3df8983a4a48b059fe29b06dc3d92c'),
}
MAX_BYTES = 1024 * 1024


class SourceRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlsplit(newurl)
        if (target.scheme != 'https' or target.hostname != 'files.pythonhosted.org'
                or target.port not in (None, 443) or target.username or target.password):
            raise ValueError('Unexpected source redirect')
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def check(raw, checksum):
    if not raw or len(raw) > MAX_BYTES or hashlib.sha256(raw).hexdigest() != checksum:
        raise ValueError('Upstream source checksum/size mismatch')


def verify(output):
    for name, (_, checksum) in SOURCES.items():
        with (output / name).open('rb') as stream:
            check(stream.read(MAX_BYTES + 1), checksum)


def download(url):
    # Normal verified HTTPS, bounded response, no archive execution/extraction.
    with build_opener(SourceRedirect()).open(url, timeout=30) as response:
        return response.read(MAX_BYTES + 1)


def stage(output, fetch=download):
    output.mkdir(parents=True, exist_ok=True)
    for name, (directory, checksum) in SOURCES.items():
        target = output / name
        if target.exists():
            with target.open('rb') as stream:
                check(stream.read(MAX_BYTES + 1), checksum)
            continue
        raw = fetch('https://files.pythonhosted.org/packages/source/' + directory + '/' + name)
        check(raw, checksum)
        with target.open('xb') as stream:
            stream.write(raw)
    verify(output)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('fetch', 'verify'))
    parser.add_argument('output', type=Path)
    args = parser.parse_args(argv)
    try:
        (stage if args.action == 'fetch' else verify)(args.output)
    except (OSError, ValueError):
        print('Pinned MPL source staging/verification failed.')
        return 2
    print('Two pinned MPL source archives verified; other source obligations remain open.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
