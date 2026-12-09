"""Verify installed http_ece code against the versioned upstream MIT notice.

No dependency imports or downloads. Git blob SHA is provenance evidence, not
an authenticity substitute; the separately pinned notice uses SHA-256.
"""
import hashlib
import importlib.metadata as metadata
import json
from pathlib import Path

NOTICE = '717363ac0c7f0883042868db171cfed1f4b423119249eac9bce5131291017ea8'
UPSTREAM_CODE = 'd69263a6d50a4fe9ea0b7bc923cddc1e09e5f6e8'


def verify(dist, notice):
    if dist.version != '1.2.1':
        raise ValueError('Recheck http_ece notice for this version')
    raw = Path(notice).read_bytes()
    if hashlib.sha256(raw).hexdigest() != NOTICE:
        raise ValueError('Unexpected http_ece notice bytes')
    code = dist.locate_file('http_ece/__init__.py').read_bytes()
    blob = hashlib.sha1(b'blob '+str(len(code)).encode('ascii')+b'\0'+code, usedforsecurity=False).hexdigest()
    if blob != UPSTREAM_CODE:
        raise ValueError('Installed http_ece code differs from upstream v1.2.1; inspect provenance')
    return {'version':dist.version,'upstream_code_git_blob':blob,
            'installed_code_sha256':hashlib.sha256(code).hexdigest(),'notice_sha256':NOTICE}


if __name__ == '__main__':
    import sys
    print(json.dumps(verify(metadata.distribution('http-ece'),sys.argv[1]),sort_keys=True))
