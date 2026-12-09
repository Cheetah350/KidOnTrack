import hashlib
from pathlib import Path
import runpy

import pytest

M = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'scripts/stage_mpl_sources.py'))


def test_stage_requires_exact_source_and_never_overwrites(tmp_path, monkeypatch):
    fixture = b'synthetic upstream source'
    checksum = hashlib.sha256(fixture).hexdigest()
    name = 'fixture.tar.gz'
    monkeypatch.setitem(M['stage'].__globals__, 'SOURCES', {name: ('f/fixture', checksum)})
    target = tmp_path / 'sources'
    with pytest.raises(ValueError):
        M['stage'](target, lambda _: b'wrong')
    assert not (target / name).exists()
    urls = []
    M['stage'](target, lambda url: urls.append(url) or fixture)
    assert urls == ['https://files.pythonhosted.org/packages/source/f/fixture/fixture.tar.gz']
    M['verify'](target)
    M['stage'](target, lambda _: pytest.fail('unnecessary download'))
    (target / name).write_bytes(b'tampered')
    with pytest.raises(ValueError):
        M['stage'](target, lambda _: pytest.fail('must not overwrite'))
    with pytest.raises(ValueError):
        M['verify'](target)
    (target / name).unlink()
    with pytest.raises(FileNotFoundError):
        M['verify'](target)


def test_source_limit_and_redirect():
    with pytest.raises(ValueError):
        M['check'](b'x' * (M['MAX_BYTES'] + 1), '0' * 64)
    for url in ('http://files.pythonhosted.org/source', 'https://other.invalid/source'):
        with pytest.raises(ValueError):
            M['SourceRedirect']().redirect_request(None, None, 302, '', {}, url)
